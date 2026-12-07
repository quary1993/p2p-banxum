// IP of Webby-Soft SRL.
// 2026-12-07 (owner decision on the Privacy & Cookie Notice v1.5, clause 7.5): the up-to-date list
// of the cookies and browser storage that Banxum uses lives in Cookie settings (before any
// consent), not in a separate cookie policy. Every item is set by Banxum itself (first party,
// the domain of the site). legalTexts.test.ts keeps this list in step with the code.

export type CookieInventoryItem = {
  /** The cookie or storage key names (several when they work together). */
  names: string[];
  purpose: string;
  lifetime: string;
};

export type CookieInventoryGroup = {
  title: string;
  choice: string;
  items: CookieInventoryItem[];
};

export const COOKIE_SET_BY = "Banxum (this website)";

export const cookieInventory: CookieInventoryGroup[] = [
  {
    title: "Necessary cookies",
    choice: "Always on: the site and your account need them.",
    items: [
      { names: ["sessionid"], purpose: "Keeps you signed in.", lifetime: "Until you sign out, at the latest 2 hours after you signed in" },
      { names: ["csrftoken"], purpose: "Protects forms against requests from other sites.", lifetime: "1 year" },
      {
        names: ["banxum_device"],
        purpose: "Recognises your browser, to show your signed-in devices and to warn you about a sign-in from a new device. Stored on our side only as a hash.",
        lifetime: "2 years"
      },
      {
        names: ["banxum_trusted"],
        purpose: "Only when you choose \"Trust this device\" at sign-in: the second factor is then not asked on this device.",
        lifetime: "30 days"
      }
    ]
  },
  {
    title: "Local storage",
    choice: "Always on: settings that you choose.",
    items: [
      { names: ["bxm-site-cookies"], purpose: "Your cookie choice and its date.", lifetime: "Until you clear it" },
      {
        names: ["banxum.appearance", "banxum.sidebarCompact", "banxum.numberFormat", "banxum-investor-language", "banxum-investor-language-unsaved"],
        purpose: "Appearance, sidebar width, number format and language.",
        lifetime: "Until you clear it"
      },
      { names: ["banxum:app-route:v1"], purpose: "The last page you opened in the app, to open it again after a reload. No personal data.", lifetime: "Until you clear it" },
      {
        names: ["banxum:marketplace-layout:v1", "banxum.overview.returnNotice", "banxum.overview.paymentUpdates"],
        purpose: "The Cards or List view of the opportunities and the notices you closed.",
        lifetime: "Until you clear it"
      },
      {
        names: ["banxum:readonly-impersonation-…"],
        purpose: "Only for Banxum staff who open a read-only support view of an account.",
        lifetime: "Until the view ends or expires"
      }
    ]
  },
  {
    title: "Session storage",
    choice: "Always on: the steps of what you are doing.",
    items: [
      {
        names: ["banxum:register-flow:v3", "banxum:login-flow:v1"],
        purpose: "The steps of registration and sign-in, with the name, email address, phone number and country you typed, so that a reload does not lose them.",
        lifetime: "Until you close the tab, finish registration or sign out"
      },
      { names: ["bxm-site-newsletter"], purpose: "The email address you subscribed with, for the confirmation message.", lifetime: "Until you close the tab" },
      { names: ["bxm-site-project-filters"], purpose: "The filters of the projects page.", lifetime: "Until you close the tab" },
      {
        names: ["banxum:marketplace-view:v1"],
        purpose: "Your account ID, search, filters and sort order for Investment opportunities.",
        lifetime: "Until you close the tab or sign out"
      },
      {
        names: ["banxum:session-expired:v1", "banxum:u33-payment-updates-dismissed"],
        purpose: "A notice after your session expired, and a notice you closed.",
        lifetime: "Until you close the tab"
      }
    ]
  },
  {
    title: "Measurement of visits (not active)",
    choice: "Optional: only with your consent.",
    items: [
      {
        names: ["None today"],
        purpose: "Banxum does not measure visits today: no analytics script is loaded and no analytics cookie is set. If we start, it runs only after your consent, and this list names the provider and its cookies first.",
        lifetime: "-"
      }
    ]
  },
  {
    title: "Advertising",
    choice: "Not used.",
    items: [{ names: ["None"], purpose: "Banxum does not use advertising or social media tracking cookies.", lifetime: "-" }]
  }
];

/** Every name of the list, for the test that compares it with the keys the code uses. */
export function cookieInventoryNames() {
  return cookieInventory.flatMap((group) => group.items.flatMap((item) => item.names));
}
