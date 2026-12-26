A ROOT compressed block's nine-byte header is validated before any codec runs: a bad tag or method, or lengths that run past the buffer, are a refusal, and each caller carries ROOT's own failure value rather than letting a wrong-length buffer through.

## Who answers what

`R__unzip_header` accepts only `ZL`/8, `CS`/8, `XZ`/0, `L4`/any method and `ZS`/1; anything else prints `Error R__unzip_header: error in header.  Values: %x%x`, sets both sizes to zero and answers 1. The shared `_check_block_header`/`_check_key_blocks` raise `FormatError` for a key whose blocks cannot add up. `TDirectoryFile._read_key` catches it and returns `None` (ROOT's `TKey::ReadObj` returns `nullptr`), a tree read answers `-1` after `Error in <TBasket::ReadBasketBuffers>` and `Error in <TBranch::GetBasket>`, `TTreeCacheUnzip::UnzipBuffer` answers `-1`, `TMessage::Uncompress` answers `-1` with `objlenRemain` in its error, and an RNTuple page raises `RException` with ROOT's wording for a short, failed or wrong-length block.

A `TMemFile` over `ZeroCopyView_t` must read through a live handle, because every read takes the caller's bytes as they are now. A memory file still being written answers `GetSize` from its writer and `WalkTKeys` checkpoints before walking; its `_settled` read reuses `_read_file`.

```mermaid
flowchart LR
    H["9-byte block header"] --> K["key payload -> FormatError -> TKey null"]
    H --> T["tree basket -> -1 + two Errors"]
    H --> C["TTreeCacheUnzip -> -1"]
    H --> M["TMessage::Uncompress -> -1"]
    H --> N["RNTuple -> RException"]
```
