import { legalConfig as c } from './legalConfig'

export interface LegalSection {
  id: string
  heading: string
  paragraphs: string[]
}

export interface LegalDoc {
  title: string
  updatedDate: string
  sections: LegalSection[]
}

export const termsContent: LegalDoc = {
  title: 'Terms of Use',
  updatedDate: c.LAST_UPDATED_TERMS,
  sections: [
    {
      id: 'eligibility',
      heading: '01 · Who May Use the Service',
      paragraphs: [
        `Matinée is operated by ${c.OPERATOR_NAME}. By accessing or using the service, you agree to be bound by these Terms of Use.`,
        'You must be at least 13 years old to use this service, or the minimum age required by the laws of your country or region. By using Matinée, you represent and warrant that you meet this requirement.',
        'If you are using the service on behalf of an organisation, you represent that you have the authority to bind that organisation to these terms.',
      ],
    },
    {
      id: 'accounts',
      heading: '02 · Accounts and Security',
      paragraphs: [
        'You are responsible for maintaining the confidentiality of your password and for all activity that occurs under your account.',
        'Please notify us immediately at ' + c.SUPPORT_EMAIL + ' if you become aware of any unauthorised use of your account or any other security breach.',
        'You may only create one account per person. Creating accounts on behalf of others, or sharing accounts between multiple people, is not permitted.',
        'You must provide accurate and complete information when creating your account, and keep it up to date.',
      ],
    },
    {
      id: 'acceptable-use',
      heading: '03 · Acceptable Use',
      paragraphs: [
        'You agree not to misuse the service. Prohibited activities include:',
        '— Attempting to reverse-engineer, scrape, or otherwise extract data from the recommendation engine or our databases.',
        '— Using the service for any unlawful purpose, or in a way that violates the rights of others.',
        '— Submitting false, manipulative, or coordinated ratings intended to influence the recommendations seen by other users.',
        '— Attempting to gain unauthorised access to any part of the service or its infrastructure.',
        'We reserve the right to suspend or terminate accounts that violate these terms.',
      ],
    },
    {
      id: 'recommendations',
      heading: '04 · Recommendations Disclaimer',
      paragraphs: [
        'Recommendations provided by Matinée are personalised suggestions generated from your stated preferences, viewing history and ratings. They are offered as a convenience and are not guarantees of quality, suitability or enjoyment.',
        'We make no representations about the content of any third-party films we recommend. You are responsible for verifying that any content is appropriate for your circumstances before watching.',
        'Recommendation quality improves as you interact with the service. Early recommendations may be less personalised until sufficient preference data has been collected.',
      ],
    },
    {
      id: 'third-party',
      heading: '05 · Third-Party Data and Services',
      paragraphs: [
        `Matinée's recommendation engine is trained in part on the MovieLens dataset, provided by GroupLens Research at the University of Minnesota. GroupLens Research is not affiliated with ${c.OPERATOR_NAME} and does not endorse or certify this service.`,
        'Film metadata (titles, posters, cast, crew) is provided by The Movie Database (TMDB). This product uses the TMDB API but is not endorsed or certified by TMDB.',
        c.LLM_PROVIDER ? `Recommendation explanations are generated with the assistance of ${c.LLM_PROVIDER}. To generate these explanations, film titles and your list of liked films are shared with ${c.LLM_PROVIDER}. No personally identifying information (such as your name, email or username) is included in these requests.` : '',
      ],
    },
    {
      id: 'availability',
      heading: '06 · Service Availability',
      paragraphs: [
        'We aim to keep Matinée available and reliable, but we do not guarantee any specific level of uptime or availability. The service may be temporarily unavailable due to maintenance, updates or events outside our control.',
        'We reserve the right to modify, suspend or discontinue any feature of the service with reasonable notice. Where changes are material, we will notify you by email or through an in-app notice.',
      ],
    },
    {
      id: 'account-closure',
      heading: '07 · Closing an Account',
      paragraphs: [
        'You may delete your account at any time from Settings → Danger zone. On deletion, your profile information, all ratings and your complete interaction history are permanently removed from our systems within 30 days.',
        'We may also suspend or terminate your account if you violate these terms, with or without notice depending on the severity of the violation.',
      ],
    },
    {
      id: 'changes',
      heading: '08 · Changes to These Terms',
      paragraphs: [
        'We may update these Terms of Use from time to time. We will notify you of material changes by email or through an in-app notice at least 14 days before they take effect.',
        'Your continued use of the service after changes take effect constitutes your acceptance of the updated terms. If you do not agree to the updated terms, you should stop using the service and may delete your account.',
      ],
    },
    {
      id: 'contact-terms',
      heading: '09 · Contact',
      paragraphs: [
        `For questions about these Terms of Use, please contact us at ${c.LEGAL_EMAIL}.`,
        `${c.OPERATOR_NAME}, ${c.REGISTERED_ADDRESS}.`,
      ],
    },
  ],
}

export const privacyContent: LegalDoc = {
  title: 'Privacy Policy',
  updatedDate: c.LAST_UPDATED_PRIVACY,
  sections: [
    {
      id: 'what-we-collect',
      heading: '01 · What We Collect',
      paragraphs: [
        'When you create an account, we collect: your display name, username, email address, and a hashed version of your password (we cannot recover your original password).',
        'During profile setup, we collect: your age group, an optional gender, an optional occupation, your selected genre preferences, up to five favourite films, and an optional free-text taste description.',
        'As you use the service, we collect: films you rate (1–5 stars), films you open (view events), and films you add to your watchlist. These interactions are used to personalise and improve your recommendations.',
        'We do not collect payment information, precise location data, device identifiers, or any biometric data.',
      ],
    },
    {
      id: 'how-we-use',
      heading: '02 · How We Use Your Data',
      paragraphs: [
        'We use your data to: generate personalised film recommendations, produce plain-English explanations for why a film was recommended, and improve recommendation quality over time.',
        'Aggregated, anonymised usage data (not linked to any individual) may be used to improve our recommendation models.',
        'We do not use your data for advertising. We do not sell, rent or share your personal data with third parties for their own marketing purposes.',
      ],
    },
    {
      id: 'storage',
      heading: '03 · Where Your Data is Stored',
      paragraphs: [
        `Your data is stored on servers operated by ${c.OPERATOR_NAME} at ${c.REGISTERED_ADDRESS}.`,
        'All data is encrypted at rest using industry-standard encryption. All data transmitted between your device and our servers is encrypted in transit using TLS.',
      ],
    },
    {
      id: 'third-parties',
      heading: '04 · Third Parties',
      paragraphs: [
        'GroupLens Research (University of Minnesota): we train on the public MovieLens dataset. No personal data is shared with GroupLens.',
        `TMDB: we query the TMDB API with film titles to retrieve metadata and poster images. Only film titles are sent — no personal data about you is included in these requests.`,
        c.LLM_PROVIDER ? `${c.LLM_PROVIDER}: to generate recommendation explanations, we send film titles and your list of liked films to ${c.LLM_PROVIDER}. No account data (name, email, username, age or occupation) is included in these requests. ${c.LLM_PROVIDER}'s own privacy policy governs how they handle this data.` : '',
      ],
    },
    {
      id: 'retention',
      heading: '05 · How Long We Keep Your Data',
      paragraphs: [
        'We keep your personal data for as long as your account is active.',
        'After you delete your account, all personal data (profile, ratings and interaction history) is permanently deleted within 30 days.',
        'Anonymised, aggregated data that cannot be linked to any individual may be retained indefinitely for model training and analytics.',
      ],
    },
    {
      id: 'security',
      heading: '06 · Security',
      paragraphs: [
        'Passwords are stored as one-way hashes using bcrypt. We cannot recover or view your original password.',
        'Sessions are managed using an httpOnly, Secure cookie that cannot be read by JavaScript running on the page.',
        'We perform regular security reviews and promptly address any vulnerabilities we discover.',
        'Despite our measures, no system is completely secure. If you believe your account has been compromised, please contact us immediately at ' + c.SUPPORT_EMAIL + '.',
      ],
    },
    {
      id: 'your-rights',
      heading: '07 · Your Rights',
      paragraphs: [
        'You have the following rights regarding your personal data:',
        'Access: download a copy of all your data from Settings → Account → Download my data.',
        'Correction: update your profile information at any time from Settings → Profile.',
        'Deletion: permanently delete your account and all associated data from Settings → Danger zone.',
        `If you have additional requests — for example, to correct data you cannot edit yourself, or to raise a complaint — please contact ${c.LEGAL_EMAIL}.`,
      ],
    },
    {
      id: 'cookies',
      heading: '08 · Cookies',
      paragraphs: [
        'We use a single cookie: a session cookie that is set after you sign in.',
        'This cookie is httpOnly (it cannot be read by JavaScript), Secure (it is only sent over HTTPS), and SameSite=Lax. It expires when you sign out or close your browser.',
        'We do not use advertising cookies, tracking pixels, analytics cookies, or any third-party cookies.',
        'Because we use only a strictly necessary session cookie, we do not display a cookie consent banner. If this policy changes, we will update this section and notify you.',
      ],
    },
    {
      id: 'children',
      heading: '09 · Children',
      paragraphs: [
        'Matinée is not directed at children under the age of 13.',
        'We do not knowingly collect personal data from children under 13. If we become aware that we have inadvertently collected data from a child under 13, we will delete it promptly.',
        'If you believe a child under 13 has provided us with personal data, please contact us at ' + c.SUPPORT_EMAIL + '.',
      ],
    },
    {
      id: 'changes-privacy',
      heading: '10 · Changes to This Policy',
      paragraphs: [
        'We may update this Privacy Policy from time to time to reflect changes in our practices or applicable law.',
        'We will notify you of material changes by email or through an in-app notice at least 14 days before they take effect.',
        'The "Last updated" date at the top of this page indicates when the policy was most recently revised.',
      ],
    },
    {
      id: 'contact-privacy',
      heading: '11 · Contact',
      paragraphs: [
        `For data protection enquiries, contact ${c.LEGAL_EMAIL}.`,
        `For general support, contact ${c.SUPPORT_EMAIL}.`,
        `${c.OPERATOR_NAME}, ${c.REGISTERED_ADDRESS}.`,
      ],
    },
  ],
}
