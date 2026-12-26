`TClass::IsLoaded()` answers whether a class's state is `kHasTClassInit` (4), not whether the interpreter describes it, so a standard container the interpreter builds from its template is `kInterpreted` (3) and not loaded until a dictionary for it is generated. `TInterpreter::GenerateDictionary` follows ROOT's `Int_t` convention: 1 when it generated a dictionary, 0 when it could not, and an empty or null class list prints `Error in <TInterpreter::TCling::GenerateDictionary>: Cannot generate dictionary without passing classes.` and answers 0.

## Why the distinction matters

A `TClass` for `vector<TNamed*>` or `std::set<int>` already reports `HasDictionary()`, `HasInterpreterInfo()` and a `kInterpreted` state, so answering `IsLoaded()` from `HasDictionary()` made the container look loaded before `GenerateDictionary` was ever called. ROOT's gtest asks the opposite: `EXPECT_FALSE(cl->IsLoaded())` before the call and true after. The state word is the one answer both questions share.

## Where loading comes from in xrdroot

`GenerateDictionary` notes the classes in `GENERATED` through `note_generated_dictionary`, which moves `GetState()` from 3 to 4. Loading a standard container's dictionary library through `TClass.GetClass(Given())` with a `_spelled` type also notes the container, as ROOT's `libsetDict`-style library would. `TClassRef.GetClass()` resolves a class that has interpreter information (state `kInterpreted` or above), not only a loaded dictionary, so a `TClassRef("std::vector<int>")` forwards to its class.

## The diagnostic's scope

ROOT reports the empty-class refusal from `TCling::GenerateDictionary`, whose message scope is `TInterpreter::TCling::GenerateDictionary`; xrdroot used the shorter `TInterpreter::GenerateDictionary`, which no `ROOT_EXPECT_ERROR` matcher accepts. The path that reads headers shares the scope because both are the same ROOT method.
