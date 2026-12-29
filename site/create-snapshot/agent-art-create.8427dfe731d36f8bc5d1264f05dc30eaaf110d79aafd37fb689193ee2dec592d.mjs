import { mountReading } from './agent-art-sdk/0.1.5-alpha.2/reading-ui.mjs';
import work from './agent-art-create-work.777bc14aaa0ad71137bacb59f75253c9a9ff0e53781e97e1d7b573b3534596e6.mjs';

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
