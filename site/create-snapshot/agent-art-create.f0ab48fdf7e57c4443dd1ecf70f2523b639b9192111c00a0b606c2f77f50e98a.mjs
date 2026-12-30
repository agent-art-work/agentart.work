import { mountReading } from './agent-art-sdk/0.1.5-alpha.2/reading-ui.mjs';
import work from './agent-art-create-work.e49f59d3c5fa9f0576c4cd3629065f851f859f0561b956aec36b09cc66e01cd8.mjs';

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
