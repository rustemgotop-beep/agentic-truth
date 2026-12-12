// Small generator for the JSON Schema subset used by this FastAPI project.
import { readFileSync, writeFileSync } from "node:fs";
const root = new URL("../", import.meta.url);
const schemas = JSON.parse(
  readFileSync(new URL("../docs/openapi.json", root), "utf8"),
).components.schemas;
function type(s = true) {
  if (s.$ref) return s.$ref.split("/").pop();
  if (s.enum) return s.enum.map((x) => JSON.stringify(x)).join(" | ");
  if (s.anyOf) return s.anyOf.map(type).join(" | ");
  if (s.type === "object") {
    if (!s.properties)
      return "Record<string, " + type(s.additionalProperties) + ">";
    return (
      "{\n" +
      Object.entries(s.properties)
        .map(
          ([k, v]) =>
            "  " +
            k +
            (s.required?.includes(k) ? "" : "?") +
            ": " +
            type(v) +
            ";",
        )
        .join("\n") +
      "\n}"
    );
  }
  if (s.type === "array") return "Array<" + type(s.items) + ">";
  if (s.format === "binary") return "File";
  if (s.type === "integer") return "number";
  if (["number", "string", "null", "boolean"].includes(s.type)) return s.type;
  if (!s || s === true || Object.keys(s).every((k) => k === "title"))
    return "unknown";
  throw Error(JSON.stringify(s));
}
const output =
  "// Generated from docs/openapi.json by npm run types.\n" +
  Object.entries(schemas)
    .map(([name, s]) => "export type " + name + " = " + type(s) + ";\n")
    .join("\n");
writeFileSync(new URL("lib/schema.ts", root), output);
