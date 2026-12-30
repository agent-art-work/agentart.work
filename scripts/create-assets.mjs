// Site-owned creation context; the published reading component stays unchanged.
import { createHash } from 'node:crypto';
import { lstatSync, readFileSync, writeFileSync, rmSync } from 'node:fs';
import path from 'node:path';
import { defineWork } from '@agent-art/protocol';

// Exact deployed files for cached Create HTML. Fresh pages use the generated pair.
const retained = [
  // alpha.3
  'agent-art-create.2437cd6e6a11b42b8e187f04e81bc6d90213721ebddc6f931e69a0501a021d7e.mjs',
  'agent-art-create-work.95d7982a185310adfdee6af36c9eac5ee9d7e59f9f619e7ea43f2fd8b5f1f983.mjs',
  // alpha.4
  'agent-art-create.5bb5a1132d4d1b49da843e1b086a80e854bb130aecd307c74ecb6a6b48acae98.mjs',
  'agent-art-create-work.a25a7cd3bd210194c458148321872e66f8a4b1f4db3e4c634749cac03948ccd3.mjs',
  // alpha.5, brief v4
  'agent-art-create.8427dfe731d36f8bc5d1264f05dc30eaaf110d79aafd37fb689193ee2dec592d.mjs',
  'agent-art-create-work.777bc14aaa0ad71137bacb59f75253c9a9ff0e53781e97e1d7b573b3534596e6.mjs',
  // alpha.5, brief v5
  'agent-art-create.f0ab48fdf7e57c4443dd1ecf70f2523b639b9192111c00a0b606c2f77f50e98a.mjs',
  'agent-art-create-work.e49f59d3c5fa9f0576c4cd3629065f851f859f0561b956aec36b09cc66e01cd8.mjs',
];

export function writeCreationAssets(root, output) {
  for (const name of retained) {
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
    if (retained.includes(file)) throw new Error(`Fresh Create must not select a retained file: ${file}`);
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
