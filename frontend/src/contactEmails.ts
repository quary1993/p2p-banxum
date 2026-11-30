// IP of Webby-Soft SRL.
/**
 * The email addresses that the public site and the investor area show, by category.
 *
 * Today every category is hq@banxum.com. To give a category its own mailbox later, set its build
 * variable (Vite reads them at build time; infra/deploy passes them to the frontend image):
 *
 *   VITE_EMAIL_DEFAULT     every category without its own value (default hq@banxum.com)
 *   VITE_EMAIL_SUPPORT     investor support: Help, account notices, legal questions
 *                          (the old name VITE_SUPPORT_EMAIL still works)
 *   VITE_EMAIL_INVESTORS   the public Contact page ("Let's talk about investing")
 *   VITE_EMAIL_BUSINESS    borrowers and loan originators
 *   VITE_EMAIL_PRIVACY     data protection requests (privacy notice)
 *   VITE_EMAIL_COMPLAINTS  complaints
 *
 * The backend has its own settings for the addresses in its emails (backend/config/settings.py:
 * CONTACT_EMAIL_DEFAULT, SUPPORT_EMAIL, PUBLIC_ENQUIRY_EMAIL, OPERATIONS_ALERT_EMAIL).
 */

type ContactEmailCategory = "support" | "investors" | "business" | "privacy" | "complaints";

const FALLBACK = "hq@banxum.com";

/** A build variable, or undefined when it is not set or empty. */
function setting(value: string | undefined) {
  const trimmed = (value ?? "").trim();
  return trimmed ? trimmed : undefined;
}

const env = import.meta.env;
const defaultEmail = setting(env.VITE_EMAIL_DEFAULT) ?? FALLBACK;

export const contactEmails: Readonly<Record<ContactEmailCategory, string>> = Object.freeze({
  support: setting(env.VITE_EMAIL_SUPPORT) ?? setting(env.VITE_SUPPORT_EMAIL) ?? defaultEmail,
  investors: setting(env.VITE_EMAIL_INVESTORS) ?? defaultEmail,
  business: setting(env.VITE_EMAIL_BUSINESS) ?? defaultEmail,
  privacy: setting(env.VITE_EMAIL_PRIVACY) ?? defaultEmail,
  complaints: setting(env.VITE_EMAIL_COMPLAINTS) ?? defaultEmail
});
