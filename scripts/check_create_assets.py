"""Check the additive creation handoff without executing browser or SDK code."""
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re


# Oldest first so the release verifier can also identify each older artifact's active pair.
RETAINED_PAIRS = (
    ('agent-art-create.2437cd6e6a11b42b8e187f04e81bc6d90213721ebddc6f931e69a0501a021d7e.mjs',
     'agent-art-create-work.95d7982a185310adfdee6af36c9eac5ee9d7e59f9f619e7ea43f2fd8b5f1f983.mjs'),  # alpha.3
    ('agent-art-create.5bb5a1132d4d1b49da843e1b086a80e854bb130aecd307c74ecb6a6b48acae98.mjs',
     'agent-art-create-work.a25a7cd3bd210194c458148321872e66f8a4b1f4db3e4c634749cac03948ccd3.mjs'),  # alpha.4
    ('agent-art-create.8427dfe731d36f8bc5d1264f05dc30eaaf110d79aafd37fb689193ee2dec592d.mjs',
     'agent-art-create-work.777bc14aaa0ad71137bacb59f75253c9a9ff0e53781e97e1d7b573b3534596e6.mjs'),  # alpha.5, brief v4
    ('agent-art-create.f0ab48fdf7e57c4443dd1ecf70f2523b639b9192111c00a0b606c2f77f50e98a.mjs',
     'agent-art-create-work.e49f59d3c5fa9f0576c4cd3629065f851f859f0561b956aec36b09cc66e01cd8.mjs'),  # alpha.5, brief v5
)
RETAINED_NAMES = frozenset(name for pair in RETAINED_PAIRS for name in pair)


class ModuleScripts(HTMLParser):
    def __init__(self):
        super().__init__()
        self.sources = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'script' and attrs.get('type') == 'module':
            self.sources.append(attrs.get('src', ''))


def check_create_assets(root, output, base=''):
    errors, allowed = [], set()
    try:
        config = json.loads((root/'site/create-agent.json').read_text())
        page = ModuleScripts()
        page.feed((output/'create/index.html').read_text())
        entries = [source for source in page.sources if '/assets/agent-art-create.' in source]
        if len(entries) != 1:
            raise ValueError('Create must select one immutable creation adapter')
        match = re.fullmatch(re.escape(base) + r'/assets/(agent-art-create\.([a-f0-9]{64})\.mjs)', entries[0])
        if not match:
            raise ValueError('Invalid creation adapter path')
        adapter_name, adapter_hash = match.groups()
        adapter_path = Path('assets')/adapter_name
        adapter_file = output/adapter_path
        if adapter_file.is_symlink(): raise ValueError('Linked creation adapter')
        adapter = adapter_file.read_bytes()
        if hashlib.sha256(adapter).hexdigest() != adapter_hash:
            raise ValueError('Creation adapter digest mismatch')
        imports = re.findall(r"from '\./(agent-art-create-work\.([a-f0-9]{64})\.mjs)'", adapter.decode())
        if len(imports) != 1:
            raise ValueError('Creation adapter must import one immutable Work')
        work_name, work_hash = imports[0]
        if adapter_name in RETAINED_NAMES or work_name in RETAINED_NAMES:
            raise ValueError('Fresh Create must select only the current pair')
        work_path = Path('assets')/work_name
        if (output/work_path).is_symlink(): raise ValueError('Linked creation Work')
        work_bytes = (output/work_path).read_bytes()
        if hashlib.sha256(work_bytes).hexdigest() != work_hash:
            raise ValueError('Creation Work digest mismatch')
        if not work_bytes.startswith(b'export default ') or not work_bytes.endswith(b';\n'):
            raise ValueError('Invalid creation Work module')
        work = json.loads(work_bytes[len(b'export default '):-2])
        expected = dict(id=config['id'], version=config['version'], title=config['label'],
                        purpose=config['purpose'], capabilities=['handoff'], conditions=config['conditions'],
                        context=[dict(id='creation-invitation', kind='text', mode='snapshot',
                                      text='\n\n'.join(config['invitation'])),
                                 *[dict(id=item['id'], kind='reference', mode='live', url=item['url'])
                                   for item in config['references']]])
        if work != expected:
            raise ValueError('Creation Work differs from its site-owned invitation')
        source = (root/'site/assets/agent-art-create.mjs').read_text()
        if source.count("'./agent-art-create-work.mjs'") != 1:
            raise ValueError('Invalid creation adapter source')
        if adapter != source.replace("'./agent-art-create-work.mjs'", "'./"+work_name+"'").encode():
            raise ValueError('Creation adapter differs from its source')
        retained = {}
        for name in RETAINED_NAMES:
            relative = Path('assets')/name
            source_file = root/'site/create-snapshot'/name
            published = output/relative
            if source_file.is_symlink() or published.is_symlink():
                raise ValueError(f'Linked retained Create asset: {name}')
            bytes_ = published.read_bytes()
            if hashlib.sha256(bytes_).hexdigest() != name.split('.')[1] or bytes_ != source_file.read_bytes():
                raise ValueError(f'Retained Create bytes differ from pin: {name}')
            retained[name] = bytes_
        for old_adapter, old_work in RETAINED_PAIRS:
            if re.findall(rb"import work from '\./([^']+)'", retained[old_adapter]) != [old_work.encode()]:
                raise ValueError('Retained Create adapter must import its original Work')
        for file in output.rglob('*.html'):
            html = file.read_text()
            if any(name in html for name in RETAINED_NAMES):
                raise ValueError('Fresh HTML must not select a retained Create pair')
            if file != output/'create/index.html' and entries[0] in html:
                raise ValueError('Creation adapter must be loaded only on Create')
        if (output/'assets/agent-art-create.mjs').exists():
            raise ValueError('Unversioned creation adapter must not be published')
        allowed.update([adapter_path, work_path, *(Path('assets')/name for name in retained)])
    except (OSError, ValueError, TypeError, KeyError, UnicodeError) as error:
        errors.append(f'cannot verify creation handoff: {error}')
    return errors, allowed
