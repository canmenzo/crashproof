# Third-party code

Everything under `src/` in these six folders is an unmodified copy of files from the upstream commit.
`target.toml` lists the git blob hash of each file, and crashproof refuses the target if one differs. Each folder
has the upstream `LICENSE`. `harness.c`, `target.toml` and the files in `tests/` are part of crashproof and under
its MIT license.

| folder | project | commit | license | files | changed |
|---|---|---|---|---|---|
| `targets/r01` | [minimp3](https://github.com/lieff/minimp3) | `7ab3f4f33b44386b2df5645319b74aada4d7f04f` | CC0-1.0 | `minimp3.h`, `minimp3_ex.h` | no |
| `targets/r05` | [minimp3](https://github.com/lieff/minimp3) | `e8d74fc64c38ba4e7f03cfeb4b30d0c25220e558` | CC0-1.0 | `minimp3.h`, `minimp3_ex.h` | no |
| `targets/r06` | [cJSON](https://github.com/DaveGamble/cJSON) | `826cd6f842ae7e46ee38bbc097f9a34f2947388d` | MIT | `cJSON.c`, `cJSON.h` | no |
| `targets/r02` | [cJSON](https://github.com/DaveGamble/cJSON) | `3ef4e4e730e5efd381be612df41e1ff3f5bb3c32` | MIT | `cJSON.c`, `cJSON.h` | no |
| `targets/r03` | [coreMQTT](https://github.com/FreeRTOS/coreMQTT) | `8f129a1eddfe92f7196da3253acc292c4331e285` | MIT | the serializer and its headers | no |
| `targets/r04` | [coreMQTT](https://github.com/FreeRTOS/coreMQTT) | `07a1be3e1011e739cd9275f6ef0eefea79efd0f2` | MIT | the serializer and its headers | no |

These are old versions with known, published bugs, or the commits that fixed them. Do not use them in a
product. Get the current version from the project.

The programs in `targets/t01` to `targets/t24` were written for crashproof and are under its MIT license.
Half of them have bugs on purpose.
