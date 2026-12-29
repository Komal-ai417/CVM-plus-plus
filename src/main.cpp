/**
 * @file main.cpp
 * @brief CVM++ entry point — REPL, script runner, and CLI interface.
 *
 * Provides three execution modes: interactive REPL with persistent state and
 * optional bytecode disassembly, single-file script execution, and bytecode
 * dump mode for debugging. Orchestrates the full compilation pipeline:
 * source -> Lexer -> Parser -> Compiler -> (optional Disassembler) -> VM.
 */
#include "lexer.h"
#include "parser.h"
#include "compiler.h"
#include "vm.h"
#include "disasm.h"
#include <cstdio>
#include <iostream>
#include <memory>
#include <string>

static constexpr const char* CVM_VERSION = "1.1.0";

/// Prints the CVM++ welcome banner shown at REPL startup.
void printBanner() {
    std::cout << "\n"
              << "  CVM++ v" << CVM_VERSION << " - Stack-based VM & Compiler\n"
              << "  ===========================================\n"
              << "  > Type 'exit' to quit.\n"
              << "  > Type 'disasm on' to view bytecode.\n\n";
}

struct RunOptions {
    bool dumpBytecode = false;  // REPL: Show disassembly alongside execution.
    bool dumpOnly = false;      // CLI: disassemble without executing.
};

bool run(const std::string& source, Compiler& compiler, VM& vm, const RunOptions& opts) {
    const auto before = compiler.declarationCount();
    try {
        Lexer lexer(source);
        auto tokens = lexer.tokenize();

        Parser parser(tokens);
        auto statements = parser.parse();
        if (parser.hadError()) return false;

        Chunk chunk = compiler.compile(statements);

        if (opts.dumpBytecode || opts.dumpOnly) {
            disassembleChunk(chunk, "Compiled Bytecode");
        }

        if (!opts.dumpOnly) {
            vm.execute(chunk);
        }
        return true;
    } catch (const CVMError& e) {
        // A failed initializer must not make an uninitialized slot visible in the REPL.
        compiler.rollbackDeclarations(before);
        std::cerr << "Error: " << e.what() << '\n';
    } catch (const std::exception& e) {
        std::cerr << "Error: " << e.what() << '\n';
        compiler.reset();
        vm.reset();
    }
    return false;
}

void repl() {
    printBanner();
    VM vm;
    Compiler compiler;
    RunOptions opts;
    std::string line;
    while (true) {
        std::cout << "cvm> ";
        if (!std::getline(std::cin, line)) break;
        if (line == "exit" || line == "quit") break;
        if (line == "disasm on") {
            opts.dumpBytecode = true;
            std::cout << "  [*] Bytecode disassembly enabled.\n";
            continue;
        }
        if (line == "disasm off") {
            opts.dumpBytecode = false;
            std::cout << "  [*] Bytecode disassembly disabled.\n";
            continue;
        }
        if (line.empty()) continue;
        
        run(line, compiler, vm, opts);
    }
}

bool runFile(const std::string& path, const RunOptions& opts) {
    std::FILE* handle = nullptr;
#ifdef _MSC_VER
    fopen_s(&handle, path.c_str(), "r");
#else
    handle = std::fopen(path.c_str(), "r");
#endif
    if (!handle) {
        std::cerr << "Could not open file: " << path << '\n';
        return false;
    }
    std::unique_ptr<std::FILE, int (*)(std::FILE*)> file(handle, std::fclose);
    std::string source;
    char buffer[8192];
    while (const auto count = std::fread(buffer, 1, sizeof buffer, file.get())) {
        source.append(buffer, count);
    }
    // An empty script is valid, but never compile a partial read.
    if (std::ferror(file.get())) {
        std::cerr << "Could not read file: " << path << '\n';
        return false;
    }
    file.reset();

    VM vm;
    Compiler compiler;
    return run(source, compiler, vm, opts);
}

void printUsage() {
    std::cout << "\n"
              << "  CVM++ v" << CVM_VERSION << "  --  Stack-based Virtual Machine & Compiler\n"
              << "  =============================================================\n"
              << "\n"
              << "  USAGE:    cvm [options] [script.cvm]\n"
              << "\n"
              << "  OPTIONS:\n"
              << "    --dump ........... Disassemble bytecode without executing\n"
              << "    --help, -h ....... Show this help message\n"
              << "    --version, -v .... Show version information\n"
              << "\n"
              << "  EXAMPLES:\n"
              << "    cvm                    Start the interactive REPL\n"
              << "    cvm script.cvm         Run a script file\n"
              << "    cvm --dump script.cvm  Disassemble a script\n"
              << "\n"
              << "  FEATURES:\n"
              << "    Integer arithmetic  |  Bitwise ops      |  Block scoping\n"
              << "    if/else/while/for   |  break/continue   |  input/print\n"
              << "    Constant folding    |  Dead-code elim.  |  Direct threading\n"
              << "\n";
}

int main(int argc, char* argv[]) {
    if (argc == 1) {
        repl();
    } else {
        RunOptions opts;
        std::string path;
        for (int i = 1; i < argc; i++) {
            std::string arg = argv[i];
            if (arg == "--dump") {
                opts.dumpOnly = true;
            } else if (arg == "--help" || arg == "-h") {
                printUsage();
                return 0;
            } else if (arg == "--version" || arg == "-v") {
                std::cout << "CVM++ v" << CVM_VERSION << "\n";
                return 0;
            } else {
                path = arg;
            }
        }
        if (path.empty()) {
            std::cerr << "Error: No script file specified.\n";
            printUsage();
            return 1;
        }
        return runFile(path, opts) ? 0 : 1;
    }
    return 0;
}
