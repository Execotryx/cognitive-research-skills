// CPU-only greedy evaluation of the v2 work file. No model APIs or external tools.
// Build against llama.cpp b13714. The runner receives prompts, opaque IDs and seeds only.
#include "llama.h"
#include "ggml-backend.h"
#include <nlohmann/json.hpp>
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <fstream>
#include <iostream>
#include <set>
#include <stdexcept>
#include <string>
#include <vector>

using json = nlohmann::json;
using Tokens = std::vector<llama_token>;
using Clock = std::chrono::steady_clock;
constexpr int capacity = 32768;
constexpr int chunk = 512;
constexpr int threads = 4;
constexpr int generation_limit = 192;
constexpr int cache_slots = 20;
constexpr int job_context = 8192;

static double elapsed(Clock::time_point start) {
    return std::chrono::duration<double>(Clock::now() - start).count();
}

static void require(bool test, const std::string &message) {
    if (!test) throw std::runtime_error(message);
}

struct Job {
    std::string id;
    int seed;
    Tokens input;
    int prefix;
    Tokens generated;
    llama_token next;
    double prefill_seconds;
};

class Engine {
    llama_model *model;
    const llama_vocab *vocab;
    llama_context *ctx;
    llama_memory_t memory;
    llama_batch_ext *batch;
    std::string architecture;
    std::vector<Tokens> cached;
    int reserved = 0;

    Tokens tokenize(const std::string &text) const {
        Tokens tokens(text.size() + 16);
        int n = llama_tokenize(vocab, text.data(), text.size(), tokens.data(), tokens.size(), false, true);
        require(n > 0, "tokenization failed");
        tokens.resize(n);
        return tokens;
    }

    int append(int slot, llama_token token, int pos, bool logits) {
        int i = llama_batch_ext_add_token(batch, slot, token);
        require(i >= 0 && llama_batch_ext_set_pos(batch, i, &pos), "batch position");
        require(llama_batch_ext_set_output_logits(batch, i, logits), "batch output");
        return i;
    }

    void evaluate() {
        int code = llama_process(ctx, LLAMA_PROCESS_TYPE_DECODE, batch);
        require(code == 0, "llama_process status " + std::to_string(code));
    }

    llama_token greedy(int i) const {
        const float *logits = llama_get_logits_ith(ctx, i);
        require(logits != nullptr, "missing logits");
        auto best = std::max_element(logits, logits + llama_vocab_n_tokens(vocab));
        require(std::isfinite(*best), "nonfinite maximum");
        return best - logits;
    }

    void copy_prefix(int source, int dest) {
        require(llama_memory_seq_pos_max(memory, dest) == -1, "slot was not empty");
        if (source < 0) return;
        llama_memory_seq_cp(memory, source, dest, -1, -1);
        require(llama_memory_seq_pos_max(memory, dest) + 1 == int(cached[source].size()), "prefix mismatch");
    }

    void prefill(int slot, const Tokens &tokens, int from) {
        require(from < int(tokens.size()), "empty suffix");
        for (int first = from; first < int(tokens.size()); first += chunk) {
            llama_batch_ext_clear(batch);
            int end = std::min(first + chunk, int(tokens.size()));
            for (int p = first; p < end; ++p) append(slot, tokens[p], p, p + 1 == end);
            evaluate();
        }
    }

    // The only reusable states are exact token prefixes ending BEFORE the case data.
    int prefix_for(const Tokens &tokens, int parent) {
        for (int i = 0; i < int(cached.size()); ++i) if (cached[i] == tokens) return i;
        int slot = cached.size();
        require(slot < cache_slots, "more distinct prefixes than expected");
        copy_prefix(parent, slot);
        int n = parent < 0 ? 0 : cached[parent].size();
        require(n < int(tokens.size()) && (parent < 0 ||
            std::equal(cached[parent].begin(), cached[parent].end(), tokens.begin())), "invalid parent");
        prefill(slot, tokens, n);
        cached.push_back(tokens);
        reserved += tokens.size() - n;
        std::cerr << "prefix " << slot << " length " << tokens.size() << " unique total " << reserved << "\n";
        return slot;
    }

    std::string decode(const Tokens &tokens) const {
        if (tokens.empty()) return "";
        std::string s(tokens.size() * 64 + 64, '\0');
        int n = llama_detokenize(vocab, tokens.data(), tokens.size(), s.data(), s.size(), false, true);
        if (n < 0) {
            s.resize(-n);
            n = llama_detokenize(vocab, tokens.data(), tokens.size(), s.data(), s.size(), false, true);
        }
        require(n >= 0, "detokenization failed");
        s.resize(n);
        return s;
    }

public:
    Engine(const char *file, const char *libs, int width) {
        ggml_backend_load_all_from_path(libs);
        llama_backend_init();
        auto mp = llama_model_default_params();
        mp.n_gpu_layers = 0;
        model = llama_model_load_from_file(file, mp);
        require(model, "model load failed");
        char arch[64];
        require(llama_model_meta_val_str(model, "general.architecture", arch, sizeof(arch)) > 0, "missing architecture");
        architecture = arch;
        require(architecture == "qwen35", "unsupported chat template");
        vocab = llama_model_get_vocab(model);
        auto cp = llama_context_default_params();
        cp.n_ctx = capacity;
        cp.n_batch = cp.n_ubatch = chunk;
        cp.n_seq_max = cache_slots + width;
        cp.n_threads = cp.n_threads_batch = threads;
        cp.kv_unified = true;
        cp.flash_attn_type = LLAMA_FLASH_ATTN_TYPE_ENABLED;
        ctx = llama_init_from_model(model, cp);
        require(ctx, "cannot create context");
        memory = llama_get_memory(ctx);
        batch = llama_batch_ext_init(ctx);
        require(batch, "cannot create batch");
    }

    ~Engine() {
        llama_batch_ext_free(batch);
        llama_free(ctx);
        llama_model_free(model);
        llama_backend_free();
    }

    Job prepare(const json &row, bool cache) {
        const std::string prompt = row.at("prompt");
        std::string text = "<|im_start|>user\n" + prompt + "<|im_end|>\n<|im_start|>assistant\n";
        if (architecture == "lfm2") text = "<|startoftext|>" + text;
        if (architecture == "qwen35") text += "<think>\n\n</think>\n\n";
        Tokens tokens = tokenize(text);
        require(decode(tokens) == text, "template round-trip");
        require(int(tokens.size()) + generation_limit <= job_context, "prompt too long");
        int prefix = -1;
        if (cache) {
            // Boundaries are before task wording and before the observations.
            auto first = text.find("Do not include intermediate reasoning.\n\n");
            auto last = text.rfind("\n{\"data\":");
            require(first != std::string::npos && last != std::string::npos && last > first, "v2 boundaries");
            for (auto bound : {first, last}) {
                auto p = tokenize(text.substr(0, bound));
                while (!p.empty() && (p.size() > tokens.size() || !std::equal(p.begin(), p.end(), tokens.begin()))) {
                    p.pop_back();
                }
                require(!p.empty(), "missing common prefix");
                prefix = prefix_for(p, prefix);
            }
        }
        return {row.at("id"), row.at("seed"), std::move(tokens), prefix, {}, 0, 0.0};
    }

    void generate(std::vector<Job> &jobs, int begin, int end, std::ostream &out, int block) {
        int required = reserved;
        for (int j = begin; j < end; ++j) {
            const auto &job = jobs[j];
            int prefix = job.prefix < 0 ? 0 : cached[job.prefix].size();
            required += job.input.size() - prefix + generation_limit;
        }
        require(required <= capacity, "insufficient space for full generation");
        auto start = Clock::now();
        for (int j = begin; j < end; ++j) {
            auto t = Clock::now();
            auto &job = jobs[j];
            int slot = cache_slots + j - begin;
            copy_prefix(job.prefix, slot);
            prefill(slot, job.input, job.prefix < 0 ? 0 : cached[job.prefix].size());
            job.next = greedy(-1);
            job.prefill_seconds = elapsed(t);
        }
        double prefill_time = elapsed(start);
        std::cerr << "prefill complete " << end << " of " << jobs.size() << " after " << prefill_time << " s\n";
        for (int step = 0; step < generation_limit; ++step) {
            llama_batch_ext_clear(batch);
            std::vector<int> active;
            for (int j = begin; j < end; ++j) {
                Job &job = jobs[j];
                if (llama_vocab_is_eog(vocab, job.next)) continue;
                job.generated.push_back(job.next);
                if (step + 1 == generation_limit) continue;
                int idx = append(cache_slots + j - begin, job.next, job.input.size() + step, true);
                require(idx == int(active.size()), "batch index drift");
                active.push_back(j);
            }
            if (active.empty()) break;
            evaluate();
            for (int i = 0; i < int(active.size()); ++i) jobs[active[i]].next = greedy(i);
        }
        double block_seconds = elapsed(start);
        for (int j = begin; j < end; ++j) {
            const Job &job = jobs[j];
            bool eog = llama_vocab_is_eog(vocab, job.next);
            json record = {{"id",job.id},{"seed",job.seed},{"raw",decode(job.generated)},
                           {"prompt_tokens",job.input.size()},{"generated_ids",job.generated},
                           {"prefix_tokens",job.prefix < 0 ? 0 : cached[job.prefix].size()},
                           {"stop",eog ? "eog" : "limit"},{"block",block},{"slot",j - begin},
                           {"block_seconds",block_seconds},{"prefill_seconds",job.prefill_seconds}};
            out << record.dump(-1, ' ', false, json::error_handler_t::replace) << '\n';
            require(llama_memory_seq_rm(memory, cache_slots + j - begin, -1, -1), "reset failed");
        }
        out.flush();
        require(bool(out), "failed to save inference results");
        std::cerr << "done " << end << " of " << jobs.size() << " prefill " << prefill_time
                  << " block " << block_seconds << " s\n";
    }
};

int main(int argc, char **argv) try {
    require(argc == 3, "live-stream model.gguf lib_directory");
    constexpr int width = 3;
    constexpr bool cache = false;
    auto &input = std::cin;
    auto &out = std::cout;
    auto start = Clock::now();
    Engine engine(argv[1], argv[2], width);
    std::string line;
    std::vector<Job> jobs;
    std::set<std::string> seen;
    while (std::getline(input, line)) {
        auto row = json::parse(line);
        require(row.size() == 3 && seen.insert(row.at("id")).second, "unexpected fields or repeated id");
        jobs.push_back(engine.prepare(row, cache));
    }
    require(input.eof() && !jobs.empty(), "empty or incomplete work");
    std::cerr << "load and prefix seconds " << elapsed(start) << "\n";
    require(out.good(), "output unavailable");
    for (int i = 0; i < int(jobs.size()); i += width) {
        engine.generate(jobs, i, std::min(i + width, int(jobs.size())), out, i / width);
    }
    std::cerr << "total seconds " << elapsed(start) << "\n";
    return 0;
} catch (const std::exception &e) {
    std::cerr << "error: " << e.what() << "\n";
    return 1;
}
