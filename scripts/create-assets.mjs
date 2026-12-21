// Site-owned creation context; the published reading component stays unchanged.
import { createHash } from 'node:crypto';
import { lstatSync, readFileSync, writeFileSync, rmSync } from 'node:fs';
import path from 'node:path';
import { defineWork } from '@agent-art/protocol';

// One deployed alpha.3 pair for cached Create HTML. Never select it on fresh pages.
const deployedAdapter = 'agent-art-create.2437cd6e6a11b42b8e187f04e81bc6d90213721ebddc6f931e69a0501a021d7e.mjs';
const deployedWork = 'agent-art-create-work.95d7982a185310adfdee6af36c9eac5ee9d7e59f9f619e7ea43f2fd8b5f1f983.mjs';

export function writeCreationAssets(root, output) {
  for (const name of [deployedAdapter, deployedWork]) {
    const source = path.join(root, 'site/create-snapshot', name);
    if (!lstatSync(source).isFile()) throw new Error(`Invalid retained Create file: ${name}`);
    const bytes = readFileSync(source);
    if (createHash('sha256').update(bytes).digest('hex') !== name.split('.')[1]) {
      throw new Error(`Retained Create digest mismatch: ${name}`);
    }
    writeFileSync(path.join(output, 'assets', name), bytes);
  }
  const config = JSON.parse(readFileSync(path.join(root, 'site/create-agent.json'), 'utf8'));
  if (!Array.isArray(config.invitation) || !config.invitation.length ||
      !config.invitation.every(text => typeof text === 'string' && text.trim()) ||
      !Array.isArray(config.references)) throw new Error('Invalid creation invitation.');
  const work = defineWork({
    id: config.id, version: config.version, title: config.label, purpose: config.purpose,
    capabilities: ['handoff'],
    context: [{ id: 'creation-invitation', kind: 'text', mode: 'snapshot', text: config.invitation.join('\n\n') },
      ...config.references.map(({ id, url }) => ({ id, kind: 'reference', mode: 'live', url }))],
    conditions: config.conditions,
  });
  const emit = (kind, bytes) => {
    const hash = createHash('sha256').update(bytes).digest('hex');
    const file = `agent-art-create${kind === 'work' ? '-work' : ''}.${hash}.mjs`;
    writeFileSync(path.join(output, 'assets', file), bytes);
    return file;
  };
  const workName = emit('work', `export default ${JSON.stringify(work).replace(/</g, '\\u003c')};\n`);
  const adapter = readFileSync(path.join(root, 'site/assets/agent-art-create.mjs'), 'utf8');
  if (adapter.split("'./agent-art-create-work.mjs'").length !== 2) throw new Error('Creation adapter must import one Work.');
  const adapterName = emit('adapter', adapter.replace("'./agent-art-create-work.mjs'", `'./${workName}'`));
  rmSync(path.join(output, 'assets/agent-art-create.mjs'));
  return { adapterPath: `assets/${adapterName}`, workPath: `assets/${workName}` };
}
