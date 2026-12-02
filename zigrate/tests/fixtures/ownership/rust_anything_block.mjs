// Fixture reconstructed from the rust-anything 3.4 `enable.rs` source excerpt (markers and the
// `name = var.name` rebinding are the parts the detector relies on; the variable name is approximate).
export function slug(s) { return s.toLowerCase().replace(/[^a-z0-9]+/g, "-"); }
export function other(s) { return s.length; }
// >>> rust-anything: slug-rs is on. `rust-anything disable src/util.mjs` removes this block.
// @ts-ignore
const __rustAnything_slug_rs = (typeof process !== "undefined" && process.env.RUST_ANYTHING_MODE !== "old") ? require("../rust/slug-rs/bridge.cjs") : null;
// @ts-ignore
if (__rustAnything_slug_rs) { slug = __rustAnything_slug_rs.slug }
// <<< rust-anything: slug-rs
