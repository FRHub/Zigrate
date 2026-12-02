import { lev } from "./text.mjs";
let s = 0; const w = ["kitten", "sitting", "flaw", "lawn", "gumbo", "gambol"];
for (let i = 0; i < 30000; i++) s += lev(w[i % 6] + "x".repeat(i % 40), w[(i + 1) % 6] + "y".repeat(i % 37));
console.log(s);
