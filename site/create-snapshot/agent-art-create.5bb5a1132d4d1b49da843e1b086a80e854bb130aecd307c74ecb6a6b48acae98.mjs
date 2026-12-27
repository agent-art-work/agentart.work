import { mountReading } from './agent-art-sdk/0.1.5-alpha.2/reading-ui.mjs';
import work from './agent-art-create-work.a25a7cd3bd210194c458148321872e66f8a4b1f4db3e4c634749cac03948ccd3.mjs';

const element = document.querySelector('#create-agent');
if (element) {
  try {
    mountReading(element, { work, label: work.title, evidence: false });
    const fallback = document.querySelector('#create-agent-fallback');
    if (fallback) fallback.hidden = true;
  } catch {
    // Keep the platform guide link available if the control cannot mount.
    element.dataset.state = 'unavailable';
  }
}
