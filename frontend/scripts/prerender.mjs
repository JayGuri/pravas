/**
 * After `vite build`: render each public page to its own HTML file, with its own title, description,
 * canonical link and structured data. Signed-in pages use shell.html; unknown URLs get a real 404.html.
 */
import { mkdir, readFile, rm, writeFile } from "node:fs/promises";
import { dirname } from "node:path";
import { metaFor, render } from "../dist-ssr/entry-server.js";

const catalog = JSON.parse(await readFile("prerender/catalog.json", "utf8"));
const template = await readFile("dist/index.html", "utf8");
const site = template.match(/property="og:image" content="([^"]*)\/og\.png"/)[1];

const esc = (s) => s.replaceAll("&", "&amp;").replaceAll('"', "&quot;").replaceAll("<", "&lt;");
const json = (v) => JSON.stringify(v).replaceAll("<", "\\u003c");
/** Function replacers: page content may contain "$&", which a string replacement would expand. */
const swap = (html, re, text) => {
  if (!re.test(html)) throw new Error(`index.html no longer matches ${re}`);
  return html.replace(re, () => text);
};

function structuredData(path) {
  if (path === "/") {
    return { "@context": "https://schema.org", "@type": "WebSite", name: "Pravas", url: `${site}/`, description: metaFor("/").description, inLanguage: "en-IN" };
  }
  const uni = catalog.university[path.split("/")[2]];
  if (!uni) return null;
  return {
    "@context": "https://schema.org",
    "@graph": [
      {
        "@type": "CollegeOrUniversity",
        name: uni.name,
        address: { "@type": "PostalAddress", addressLocality: uni.city, addressCountry: { UK: "GB", Ireland: "IE", UAE: "AE" }[uni.country] },
        ...(uni.website && { url: uni.website.startsWith("http") ? uni.website : `https://${uni.website}` }),
      },
      {
        "@type": "BreadcrumbList",
        itemListElement: [
          { "@type": "ListItem", position: 1, name: "Universities", item: `${site}/universities` },
          { "@type": "ListItem", position: 2, name: uni.name, item: `${site}${path}` },
        ],
      },
    ],
  };
}

async function page(path, file) {
  const { html, state } = await render(path, catalog);
  if (!/<h1[\s>]/.test(html)) throw new Error(`${path} rendered without a heading`);
  const meta = metaFor(path, catalog.university[path.split("/")[2]]);
  const ld = structuredData(path);
  let out = template;
  out = swap(out, /<title>[^<]*<\/title>/, `<title>${esc(meta.title)}</title>`);
  out = swap(out, /<meta name="description"[^>]*>/, `<meta name="description" content="${esc(meta.description)}" />`);
  out = swap(out, /<meta property="og:title"[^>]*>/, `<meta property="og:title" content="${esc(meta.title)}" />`);
  out = swap(out, /<meta property="og:description"[^>]*>/, `<meta property="og:description" content="${esc(meta.description)}" />`);
  out = swap(out, /<\/head>/, [
    `<meta name="robots" content="${meta.indexable ? "index, follow" : "noindex, follow"}" />`,
    ...(meta.indexable ? [`<link rel="canonical" href="${site}${path}" />`, `<meta property="og:url" content="${site}${path}" />`] : []),
    ...(ld ? [`<script type="application/ld+json">${json(ld)}</script>`] : []),
    "</head>",
  ].join("\n    "));
  out = swap(out, /<div id="root"><\/div>/, `<div id="root" data-path="${path}">${html}</div>\n    <script id="query-state" type="application/json">${json(state)}</script>`);
  await mkdir(dirname(`dist/${file}`), { recursive: true });
  await writeFile(`dist/${file}`, out);
}

await writeFile("dist/shell.html", swap(template, /<\/head>/, '<meta name="robots" content="noindex, follow" />\n  </head>'));
const paths = ["/universities", "/scholarships", "/costs", "/privacy", "/terms", ...catalog.universities.map((u) => `/universities/${u.id}`)];
for (const p of paths) await page(p, `${p.slice(1)}/index.html`);
await page("/404", "404.html");
await page("/", "index.html");
await rm("dist-ssr", { recursive: true });
console.log(`prerendered ${paths.length + 2} pages`);
