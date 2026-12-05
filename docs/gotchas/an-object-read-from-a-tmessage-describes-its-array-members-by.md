---
title: "An object read from a TMessage describes its array members by their two members"
kind: "gotcha"
summary: "A TMessage carries no streamer infos, so a TProfile read out of one hands back fBinEntries as {\"TArray\",\"fArray\"} and Profile.__init__ must unwrap it before counting bins."
tags: [message, socket, reader, tprofile, streamer-info]
created: "2026-12-04T17:50:25.208Z"
updated: "2026-12-04T17:50:25.208Z"
---
Reading an object out of a `TMessage` uses the descriptions committed in `winfo.INFOS` (`reader_for` with an empty `Catalogue`), because a message carries no `TStreamerInfo` records - ROOT's reader has its dictionaries, and so has this one. A member whose type is one of ROOT's array classes then comes back the way `rdobjects._array_read` hands arrays over: `{"TArray": {"fN": n}, "fArray": values}`, not the bare NumPy array a file's reader gives, because the file describes the array class itself. `Profile.__init__` counted that dict (`len(...) == 2`) and refused every `TProfile` that crossed a socket with "keeps the weights of only 2 of them".

## What to do

`src/xrdroot/profile.py`'s `_reread(members, "fBinEntries", "fBinSumw2")` takes `fArray` out of the wrapped shape before the bins are counted, so both shapes build the same profile. Any other reader that counts one of ROOT's array members should do the same.

## Evidence

`tests/test_pyroot_net_message.py::test_a_profile_in_a_message_keeps_the_weights_of_every_bin`, and `spyserv.C` answering `get hprof` over a socket.
