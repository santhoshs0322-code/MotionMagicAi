const landingPage = document.body.dataset.landingPage;
const csrfToken = document.querySelector('meta[name="csrf-token"]').content;

function track(action, target = '') {
  const url = '/app/landing-activity/';
  const event = {page: landingPage, action, target};
  const beacon = new URLSearchParams({...event, csrfmiddlewaretoken: csrfToken});
  if (navigator.sendBeacon?.(url, beacon)) return;
  fetch(url, {
    method: 'POST',
    credentials: 'same-origin',
    keepalive: true,
    headers: {'Content-Type': 'application/json', 'X-CSRFToken': csrfToken},
    body: JSON.stringify(event),
  }).catch(() => {});
}

function trackLink(event) {
  const link = event.target.closest('[data-landing-action]');
  if (link) track(link.dataset.landingAction, link.dataset.landingTarget);
}

document.addEventListener('click', trackLink);
document.addEventListener('auxclick', event => {
  if (event.button === 1) trackLink(event);
});

for (const video of document.querySelectorAll('main video')) {
  video.addEventListener('playing', () => track('landing_demo_play'), {once: true});
  video.addEventListener('ended', () => track('landing_demo_end'), {once: true});
}
