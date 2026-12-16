// Helper for widget modules: load `<name>.schema.json` next to the module.
// Usage in widgets/<name>.js:  export const schema = await schemaFor(import.meta.url);
export async function schemaFor(moduleUrl) {
  const url = new URL(moduleUrl.replace(/\.js(\?.*)?$/, '.schema.json'));
  const res = await fetch(url);
  if (!res.ok) throw new Error(`cannot load ${url.pathname}`);
  return res.json();
}
