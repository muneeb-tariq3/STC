# Fonts

Both fonts are **present and registered at startup** by
`Application._register_fonts`. They are also optional: remove them and STC
falls back to the platform UI font (Segoe UI), rendering icons as blanks.

They were fetched from the Google Fonts API as static TTF and verified to load
under `QFontDatabase` with the family names `Inter` and
`Material Symbols Outlined` — the exact names `Tokens.qml` expects.

| File | Family | Used for | Licence | Source |
|---|---|---|---|---|
| `Inter-Regular.ttf` | Inter | All text (`Tokens.fontFamily`) | SIL OFL 1.1 | https://github.com/rsms/inter/releases |
| `MaterialSymbolsOutlined.ttf` | Material Symbols Outlined | All icons (`Icon.qml`) | Apache-2.0 | https://github.com/google/material-design-icons/tree/master/variablefont |

The supplied design uses Inter at weights 400 / 500 / 600 and Material Symbols
Outlined ligature names (`dashboard`, `folder_open`, `task_alt`, …). Drop the
variable versions in here under the filenames above; they are picked up
on next launch (registration happens in Python, before QML loads).

Both licences permit redistribution inside the packaged application. Neither is
downloaded automatically — nothing in STC fetches anything at runtime.
