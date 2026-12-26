# ROOT's option parser groups only one-letter short flags and stops at the first mistake

ROOT's `RCmdLineOpts` is the small C++ parser ROOT's tools embed, not an argparse clone. Its tests pin the traps: a parse stops at the first error, a repeated flag names the value it already holds, and a single-dash word groups letters only while every short flag has one letter and none takes a prefix argument.

## The edges its tests pin

- A group expands to synthetic `-a`, `-b`, `-c` words, so a value-taking letter in the middle sees the next synthetic `-` and reports `Missing argument for flag -c`; only the last letter takes the following original word.
- `--name=value` splits on the first `=`, while `-name=value` is one whole single-dash spelling. A `kFlagPrefixArg` flag takes the rest of its own word before any `=` split, so `--D=name` stores `=name`.
- Positional words are kept around flags, `--` ends option parsing, and an error returns with earlier values retained.
- `AddFlag` refuses a prefix flag that shadows or is shadowed by an existing spelling, and refuses `kFlagPrefixArg` on a switch; `GetFlagValueAs<T>` parses the whole value and returns `std::nullopt` when absent.
