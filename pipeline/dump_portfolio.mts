// Loads the portfolio's content file and prints the exported objects as JSON.
// Run with: npx tsx pipeline/dump_portfolio.mts <path to lib/data.ts>
import { pathToFileURL } from "node:url";

const EXPORTS: Record<string, string> = {
  profile: "profile",
  readme: "readme",
  headlines: "HEADLINES",
  experience: "EXPERIENCE",
  projects: "PROJECTS",
  skills: "SKILLS",
  education: "EDUCATION",
  certificates: "CERTIFICATES",
  site_url: "SITE_URL",
  resume_url: "RESUME_URL",
};

const loaded = await import(pathToFileURL(process.argv[2]).href);
const source = loaded.PROJECTS === undefined && loaded.default ? { ...loaded.default, ...loaded } : loaded;

const out: Record<string, unknown> = {};
const missing: string[] = [];
for (const [key, name] of Object.entries(EXPORTS)) {
  if (source[name] === undefined) missing.push(name);
  else out[key] = source[name];
}
if (missing.length) {
  console.error(`portfolio content file is missing exports: ${missing.join(", ")}`);
  process.exit(2);
}
process.stdout.write(JSON.stringify(out));
