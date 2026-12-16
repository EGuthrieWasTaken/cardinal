# Vendored assets

Served from the app's own origin so lessons render with no network access
(the installable app in M1 cannot depend on a CDN). Pin versions here.

| Asset | Version | License | Files |
|---|---|---|---|
| KaTeX | 0.16.9 (the version the prototype used) | MIT, `katex/LICENSE` | `katex/katex.mjs`, `katex/katex.min.css` (woff2 fonts only), `katex/fonts/*.woff2` |
| Figtree (variable, latin and latin-ext) | `@fontsource-variable/figtree` 5.3.1 | SIL OFL 1.1, `figtree/LICENSE` | `figtree/figtree.css`, `figtree/*.woff2` |

To update KaTeX, install the new version with npm in a scratch folder, copy
`dist/katex.mjs`, `dist/fonts/*.woff2` and `dist/katex.min.css` (keeping only
the `woff2` source in each `@font-face`), and record the version above. Run the
browser tests: a KaTeX update can change how expressions render.
