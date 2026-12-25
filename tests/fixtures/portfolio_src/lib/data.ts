import type { Project } from "./types";
import { EXTRA } from "./extra";

export const SITE_URL = "https://example.test";
export const RESUME_URL = "/resume.pdf";

export const profile = {
  name: "Test Person",
  title: "Engineer",
  focus: "testing",
  location: "Nowhere",
  openToWork: true,
  email: "t@example.test",
  github: "github.com/test",
  linkedin: "linkedin.com/in/test",
};

export const readme = {
  tagline: "I test things.",
  glance: [["role", "Engineer"], ["focus", "testing"], ["based", "Nowhere"], ["now", "Alpha"], ["status", "open"]] as [string, string][],
};

export const HEADLINES = [{ value: "1", label: "thing" }];
export const EXPERIENCE = [{ role: "Engineer", company: "Acme", file: "acme.sql", span: "2020 — 2021", tenure: "1 yr", highlight: { value: "9", label: "nines" } }];
export const PROJECTS: Project[] = [{ name: "Alpha", approach: "First sentence. Second sentence." }];
export const SKILLS = [{ name: "languages", tools: ["Python"], accent: "blue" }];
export const EDUCATION = [{ school: "School", degree: "M.S. Testing", span: "2020 — 2022" }];
export const CERTIFICATES = [{ title: "Cert", issuer: "Issuer", span: "2026" }];

export const photoCount = EXTRA.length;
