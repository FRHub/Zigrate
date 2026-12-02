export function lev(a, b) {
  const row = Array.from({ length: b.length + 1 }, (_, j) => j);
  for (let i = 0; i < a.length; i++) {
    let prev = row[0]; row[0] = i + 1;
    for (let j = 0; j < b.length; j++) {
      const t = row[j + 1];
      row[j + 1] = Math.min(row[j + 1] + 1, row[j] + 1, prev + (a.charCodeAt(i) === b.charCodeAt(j) ? 0 : 1));
      prev = t;
    }
  }
  return row[b.length];
}
