(() => {
  const CANDIDATE = {
    firstName: "Javier Alejandro",
    lastName: "Monterroso Lopez",
    fullName: "Javier Alejandro Monterroso Lopez",
    email: "jvmonteros98@gmail.com",
    phone: "+33753425809",
    phoneLocal: "0753425809",
    address: "9 Rue De L'Abreuvoir",
    postalCode: "92400",
    city: "Courbevoie",
    location: "Paris, France",
    country: "France",
    linkedin: "https://www.linkedin.com/in/xvimnt",
    github: "https://github.com/xvimnt",
    school: "ECE Paris – OMNES Education",
    degree: "Bachelor in Artificial Intelligence (Bac+3)",
    languages: "English (C1 - Fluent), French (C1 - Fluent), Spanish (Native)",
    summary:
      "Senior Full-Stack & AI Software Engineer with 6+ years of production experience (Python/FastAPI/Django, TypeScript/React/Next.js/NestJS, LLM integration). Based in Paris (Courbevoie), fluent in English, French, and Spanish.",
  };

  function setNativeValue(el, value) {
    const proto = el.tagName === "TEXTAREA" ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
    const setter = Object.getOwnPropertyDescriptor(proto, "value")?.set;
    if (setter) {
      setter.call(el, value);
    } else {
      el.value = value;
    }
    el.dispatchEvent(new Event("input", { bubbles: true }));
    el.dispatchEvent(new Event("change", { bubbles: true }));
    el.dispatchEvent(new Event("blur", { bubbles: true }));
  }

  function getLabel(el) {
    const parts = [];
    if (el.id) {
      const l = document.querySelector(`label[for="${CSS.escape(el.id)}"]`);
      if (l) parts.push(l.innerText);
    }
    if (el.labels && el.labels.length) {
      for (const l of el.labels) parts.push(l.innerText);
    }
    parts.push(el.getAttribute("aria-label") || "");
    parts.push(el.getAttribute("placeholder") || "");
    parts.push(el.getAttribute("name") || "");
    parts.push(el.getAttribute("id") || "");
    const box = el.closest(".field, .select, fieldset, [class*='field'], [class*='question']");
    if (box) {
      const heading = box.querySelector("label, legend");
      if (heading) parts.push(heading.innerText);
    }
    return parts.join(" ").toLowerCase().trim();
  }

  function isVisible(el) {
    return el.offsetParent !== null && !el.disabled && !el.readOnly;
  }

  let filled = 0;

  // 1. Text / email / tel / url / number inputs & textareas
  const inputs = Array.from(document.querySelectorAll("input, textarea")).filter(isVisible);
  for (const el of inputs) {
    const type = (el.getAttribute("type") || "text").toLowerCase();
    if (["hidden", "file", "checkbox", "radio", "submit", "button", "password"].includes(type)) continue;
    if (el.getAttribute("role") === "combobox") continue;
    if ((el.className || "").toString().includes("select__input")) continue;
    if (el.value && el.value.trim().length > 0) continue;

    const lbl = getLabel(el);
    let val = null;

    if (lbl.includes("first name") || lbl.includes("first_name") || lbl.includes("prénom") || lbl.includes("prenom")) {
      val = CANDIDATE.firstName;
    } else if (lbl.includes("last name") || lbl.includes("last_name") || lbl.includes("nom de famille") || lbl.includes("surname") || (/\bnom\b/.test(lbl) && !lbl.includes("prenom"))) {
      val = CANDIDATE.lastName;
    } else if (lbl.includes("full name") || lbl.includes("full_name") || lbl.includes("your name") || lbl.includes("nom complet") || lbl.includes("_systemfield_name")) {
      val = CANDIDATE.fullName;
    } else if (type === "email" || lbl.includes("email") || lbl.includes("e-mail") || lbl.includes("courriel")) {
      val = CANDIDATE.email;
    } else if (type === "tel" || lbl.includes("phone") || lbl.includes("téléphone") || lbl.includes("telephone") || lbl.includes("mobile")) {
      val = CANDIDATE.phone;
    } else if (lbl.includes("linkedin")) {
      val = CANDIDATE.linkedin;
    } else if (lbl.includes("github") || lbl.includes("portfolio") || lbl.includes("website") || lbl.includes("site web")) {
      val = CANDIDATE.github;
    } else if (lbl.includes("postal") || lbl.includes("zip") || lbl.includes("code postal")) {
      val = CANDIDATE.postalCode;
    } else if (lbl.includes("address") || lbl.includes("adresse")) {
      val = CANDIDATE.address;
    } else if (lbl.includes("city") || lbl.includes("ville") || lbl.includes("location") || lbl.includes("localisation")) {
      val = CANDIDATE.location;
    } else if (lbl.includes("country") || lbl.includes("pays")) {
      val = CANDIDATE.country;
    } else if (lbl.includes("school") || lbl.includes("university") || lbl.includes("école") || lbl.includes("ecole")) {
      val = CANDIDATE.school;
    } else if (lbl.includes("degree") || lbl.includes("diplôme") || lbl.includes("diplome")) {
      val = CANDIDATE.degree;
    } else if (lbl.includes("language") || lbl.includes("langue")) {
      val = CANDIDATE.languages;
    } else if (el.tagName === "TEXTAREA" && (lbl.includes("about") || lbl.includes("summary") || lbl.includes("why") || lbl.includes("motivation") || lbl.includes("message"))) {
      val = CANDIDATE.summary;
    }

    if (val) {
      setNativeValue(el, val);
      filled++;
    }
  }

  // 2. Native <select> — strict truthful matches ONLY (never guess option[0]!)
  const knownLangs = ["english", "anglais", "french", "français", "francais", "spanish", "espagnol"];
  const foreignLangs = ["arabic", "arabe", "dutch", "nederlands", "german", "deutsch", "italian", "italien", "chinese", "mandarin", "japanese", "russian", "portuguese"];
  const foreignCities = ["amsterdam", "netherlands", "holland", "rotterdam", "utrecht", "london", "berlin", "munich", "zurich", "dublin", "stockholm"];
  const negKw = ["rqth", "disability", "handicap", "sponsorship", "require a visa", "need a visa"];

  for (const s of Array.from(document.querySelectorAll("select")).filter(isVisible)) {
    if (s.value && s.selectedIndex > 0) continue;
    const opts = Array.from(s.options).filter(o => o.value && !o.disabled);
    if (!opts.length) continue;
    const lbl = getLabel(s);
    let pick = null;

    if (lbl.includes("gender") || lbl.includes("genre") || lbl.includes("sexe") || lbl.includes("pronoun")) {
      pick = opts.find(o => {
        const t = o.text.trim().toLowerCase();
        return t === "male" || t === "man" || t === "homme" || t === "masculin" || t.includes("he/him") || t.includes("he/his");
      });
    } else if (foreignLangs.some(k => lbl.includes(k)) || foreignCities.some(k => lbl.includes(k)) || negKw.some(k => lbl.includes(k))) {
      pick = opts.find(o => ["no", "non", "none", "aucun"].includes(o.text.trim().toLowerCase()));
    } else if (knownLangs.some(k => lbl.includes(k))) {
      pick = opts.find(o => ["fluent", "c1", "native", "professional", "courant", "bilingue", "yes", "oui"].some(w => o.text.toLowerCase().includes(w)));
    } else if (lbl.includes("country") || lbl.includes("pays")) {
      pick = opts.find(o => o.text.trim().toLowerCase() === "france");
    } else if (lbl.includes("paris") || lbl.includes("france")) {
      pick = opts.find(o => ["yes", "oui"].includes(o.text.trim().toLowerCase()));
    }

    if (pick) {
      s.value = pick.value;
      s.dispatchEvent(new Event("change", { bubbles: true }));
      filled++;
    }
  }

  // 3. Consent / privacy / GDPR checkboxes ONLY (never check multi-select languages/locations blindly!)
  const consentKw = ["consent", "privacy", "rgpd", "gdpr", "terms", "conditions", "politique de confidentialité"];
  for (const cb of Array.from(document.querySelectorAll("input[type='checkbox']")).filter(isVisible)) {
    if (cb.checked) continue;
    const lbl = getLabel(cb);
    if (consentKw.some(k => lbl.includes(k))) {
      cb.click();
      filled++;
    }
  }

  return { filled };
})();
