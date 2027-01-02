"""
Shared live-DOM blocker classifier for external ATS portals.
Strictly read-only detection — never interacts with, clicks, or bypasses CAPTCHAs.

Returns a dict:
  {
    "kind": "captcha" | "account_required" | "closed" | "form_actionable",
    "reason": "<human-readable detail>"
  }
"""

from typing import Dict
from playwright.async_api import Page


async def detect_blocker(page: Page) -> Dict[str, str]:
    """Inspect the current page DOM and classify any real blocker accurately."""
    try:
        info = await page.evaluate("""() => {
            const url = (location.href || '').toLowerCase();
            const title = (document.title || '').toLowerCase();
            const body = (document.body ? document.body.innerText : '').toLowerCase();

            // 1. Check for real VISIBLE CAPTCHA / Turnstile / DataDome iframes
            const capIframes = Array.from(document.querySelectorAll(
                "iframe[src*='recaptcha' i], iframe[src*='hcaptcha' i], iframe[src*='challenges.cloudflare.com' i], iframe[src*='turnstile' i], iframe[src*='captcha-delivery.com' i], iframe[title*='challenge' i]"
            ));
            const visCapIframe = capIframes.find(f => {
                const r = f.getBoundingClientRect();
                const style = window.getComputedStyle(f);
                const inFlowOrFixed = f.offsetParent !== null || style.position === 'fixed';
                return (
                    r.width > 80 &&
                    r.height > 60 &&
                    inFlowOrFixed &&
                    style.visibility !== 'hidden' &&
                    style.display !== 'none' &&
                    style.opacity !== '0'
                );
            });

            // 2. Check for visible anti-bot interstitial / security code text
            const captchaTextMarkers = [
                'attention required! | cloudflare',
                'just a moment...',
                'un instant',
                'security check',
                'performing security verification',
                'request could not be satisfied',
                'verify you are human',
                'datadome',
                'security verification code',
                'enter the security code',
                'verification code sent to',
            ];
            const hitCapText = captchaTextMarkers.find(m => title.includes(m) || body.includes(m));

            // 3. Check if an actual application form (file input or name+email inputs) is visible
            const hasFileInput = document.querySelectorAll("input[type='file']").length > 0;
            const hasEmailInput = Array.from(document.querySelectorAll("input[type='email'], input[name*='email' i]"))
                .some(el => el.offsetParent !== null);
            const hasPasswordVisible = Array.from(document.querySelectorAll("input[type='password']"))
                .some(el => el.offsetParent !== null);

            // 4. Check closed / 404 markers
            const closedMarkers = [
                '404.homerun.co',
                'page not found',
                'job not found',
                'unable to load the page',
                'job id provided may not be valid',
                'job posting has been removed',
                'this job is no longer available',
                'posting has been closed',
                'no longer open',
                "offre n'est plus disponible",
                'poste pourvu',
                'cette offre a expiré',
                'cette offre a été supprimée',
            ];
            const hitClosed = closedMarkers.find(m => url.includes(m) || title.includes(m) || body.includes(m));

            // 4b. Check application rate-limit / cooldown markers (e.g. Ashby 90/180-day limits)
            const rateLimitMarkers = [
                'this job has application limits',
                'limit candidates to',
                'within a 90 day window',
                'within a 180 day window',
                "you've reached this limit",
                'you’ve reached this limit',
                'you have reached this limit',
                'check back and apply again once this period has passed',
                'already received multiple applications',
                'our records show you applied',
                'please wait before applying again',
                'limite de candidatures',
                'nombre maximum de candidatures',
            ];
            const hitRateLimit = rateLimitMarkers.find(m => body.includes(m));

            // 5. Check account / login wall markers
            const authUrlMarkers = ['/login', '/log-in', '/signin', '/sign-in', '/authenticate', '/register', '/signup'];
            const authTextMarkers = [
                'create an account',
                'créer un compte',
                'je me crée un espace candidat',
                'sign in to apply',
                'log in to apply',
                'connectez-vous pour postuler',
                'identifiez-vous pour postuler',
                'please sign in to continue',
            ];
            const hitAuthUrl = authUrlMarkers.find(m => url.includes(m));
            const hitAuthText = authTextMarkers.find(m => body.includes(m));

            return {
                url,
                title: title.slice(0, 80),
                visCapSrc: visCapIframe ? (visCapIframe.src || '').slice(0, 80) : '',
                hitCapText: hitCapText || '',
                hasFileInput,
                hasEmailInput,
                hasPasswordVisible,
                hitClosed: hitClosed || '',
                hitRateLimit: hitRateLimit || '',
                hitAuthUrl: hitAuthUrl || '',
                hitAuthText: hitAuthText || '',
            };
        }""")
    except Exception as e:
        return {"kind": "form_actionable", "reason": f"DOM inspect skipped: {e}"}

    if info["visCapSrc"]:
        return {"kind": "captcha", "reason": f"Visible CAPTCHA iframe ({info['visCapSrc']})"}
    if info["hitCapText"]:
        return {"kind": "captcha", "reason": f"Anti-bot / verification challenge ({info['hitCapText']})"}
    if info["hitClosed"] and not info["hasFileInput"]:
        return {"kind": "closed", "reason": f"Job closed / 404 ({info['hitClosed']})"}
    if info["hitRateLimit"]:
        return {"kind": "rate_limit", "reason": f"Application limit / cooldown ({info['hitRateLimit']})"}
    if info["hasPasswordVisible"] and not info["hasFileInput"]:
        return {"kind": "account_required", "reason": "Visible password login / account creation form"}
    if (info["hitAuthUrl"] or info["hitAuthText"]) and not info["hasFileInput"]:
        detail = info["hitAuthText"] or info["hitAuthUrl"]
        return {"kind": "account_required", "reason": f"Account creation / sign-in required ({detail})"}
    return {"kind": "form_actionable", "reason": "No CAPTCHA or account wall detected — form is actionable"}
