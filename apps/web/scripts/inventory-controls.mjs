import fs from "node:fs";
import path from "node:path";
import ts from "typescript";

// Source inventory complements browser evidence; presence never implies acceptance.
const root = path.resolve(import.meta.dirname, "../../..");
const source = path.join(root, "apps/web/src");
const files = directory => fs.readdirSync(directory, { withFileTypes: true }).flatMap(entry =>
  entry.isDirectory() ? files(path.join(directory, entry.name)) : [path.join(directory, entry.name)]);
const rows = [];
const routes = [];
for (const file of files(source).filter(file => file.endsWith(".tsx"))) {
  const text = fs.readFileSync(file, "utf8");
  const ast = ts.createSourceFile(file, text, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
  const relative = path.relative(root, file).replaceAll("\\", "/");
  if (file.endsWith(`${path.sep}page.tsx`)) routes.push(relative);
  function visit(node) {
    if (ts.isJsxOpeningElement(node) || ts.isJsxSelfClosingElement(node)) {
      const tag = node.tagName.getText(ast);
      if (["button", "input", "textarea", "select", "a", "Link", "summary"].includes(tag)) {
        const attributes = Object.fromEntries(node.attributes.properties.filter(ts.isJsxAttribute)
          .map(attribute => [attribute.name.getText(ast), attribute.initializer?.getText(ast) ?? "true"]));
        let parent = node.parent;
        while (parent && !(ts.isJsxElement(parent) && ["label", "form"].includes(parent.openingElement.tagName.getText(ast)))) parent = parent.parent;
        const element = ts.isJsxElement(node.parent) ? node.parent : node;
        const line = ast.getLineAndCharacterOfPosition(node.getStart(ast)).line + 1;
        rows.push({id: `${relative}:${line}:${rows.length + 1}`, file: relative, line, tag,
          attributes, source: element.getText(ast).replace(/\s+/g, " ").slice(0, 600),
          context: parent?.getText(ast).replace(/\s+/g, " ").slice(0, 600) ?? "",
          status: "NOT TESTED", evidence: "Source discovery only; see functional report for exercised scenarios."});
      }
    }
    ts.forEachChild(node, visit);
  }
  visit(ast);
}
const out = path.join(root, "docs/functional-control-inventory.json");
fs.writeFileSync(out, JSON.stringify({
  counting: "JSX control declaration sites, not rendered instances. Mapped records and conditional states expand at runtime. Status is conservative; never inferred from source or test names.",
  routes, totalDeclarationSites: rows.length, controls: rows,
}, null, 2) + "\n");
console.log(`${routes.length} page files; ${rows.length} control declaration sites written to ${out}`);
