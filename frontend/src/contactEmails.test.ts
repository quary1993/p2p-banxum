// IP of Webby-Soft SRL.
import { afterEach, describe, expect, test, vi } from "vitest";

async function load() {
  vi.resetModules();
  return (await import("./contactEmails")).contactEmails;
}

describe("contactEmails", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
  });

  test("every category is hq@banxum.com without settings", async () => {
    for (const name of ["VITE_EMAIL_DEFAULT", "VITE_EMAIL_SUPPORT", "VITE_SUPPORT_EMAIL", "VITE_EMAIL_INVESTORS", "VITE_EMAIL_BUSINESS", "VITE_EMAIL_PRIVACY", "VITE_EMAIL_COMPLAINTS"]) {
      vi.stubEnv(name, "");
    }
    expect(await load()).toEqual({
      support: "hq@banxum.com",
      investors: "hq@banxum.com",
      business: "hq@banxum.com",
      privacy: "hq@banxum.com",
      complaints: "hq@banxum.com"
    });
  });

  test("a category's own setting wins over the default; the old support name still works", async () => {
    vi.stubEnv("VITE_EMAIL_DEFAULT", "team@banxum.example");
    vi.stubEnv("VITE_EMAIL_INVESTORS", " investors@banxum.example ");
    vi.stubEnv("VITE_EMAIL_SUPPORT", "");
    vi.stubEnv("VITE_SUPPORT_EMAIL", "help@banxum.example");
    const emails = await load();
    expect(emails.investors).toBe("investors@banxum.example");
    expect(emails.support).toBe("help@banxum.example");
    expect(emails.business).toBe("team@banxum.example");
    expect(emails.privacy).toBe("team@banxum.example");
  });
});
