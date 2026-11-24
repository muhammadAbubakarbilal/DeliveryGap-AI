import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const fixturePath = resolve(process.argv[2] ?? 'datasets/eval/shopflow-v1.json');
const fixtureUrl = pathToFileURL(fixturePath);
const fixture = JSON.parse(await readFile(fixtureUrl, 'utf8'));
const source = await readFile(new URL(fixture.source_path, fixtureUrl), 'utf8');
const labels = new Set([
  'IN_SCOPE', 'POTENTIAL_SCOPE_ADDITION', 'CONFLICT', 'AMBIGUOUS', 'INSUFFICIENT_EVIDENCE',
]);
assert.equal(fixture.synthetic, true);
assert.ok(['development', 'held_out'].includes(fixture.split), 'Unknown evaluation split');
assert.ok(['pending_human_review', 'human_reviewed'].includes(fixture.review_status),
  'Unknown evaluation review status');
assert.ok(typeof fixture.family_id === 'string' && fixture.family_id.trim());
assert.ok(typeof fixture.baseline_fixture_id === 'string' && fixture.baseline_fixture_id.trim());
assert.ok(Array.isArray(fixture.requirements) && fixture.requirements.length > 0);
assert.ok(Array.isArray(fixture.cases) && fixture.cases.length > 0);
if (fixture.review_status === 'human_reviewed') {
  assert.equal(fixture.split, 'held_out', 'Human-reviewed quality evaluation requires held-out data');
  assert.ok(fixture.review && typeof fixture.review === 'object');
  assert.ok(typeof fixture.review.reviewer === 'string' && fixture.review.reviewer.trim());
  assert.ok(typeof fixture.review.reviewed_at === 'string' && fixture.review.reviewed_at.trim());
  assert.ok(typeof fixture.review.adjudication === 'string' && fixture.review.adjudication.trim());
  assert.ok(Array.isArray(fixture.held_out_of) && fixture.held_out_of.length > 0,
    'Held-out fixtures must identify the development families excluded');
  assert.ok(!fixture.held_out_of.includes(fixture.family_id),
    'Held-out family must be distinct from its development families');
} else {
  assert.equal(fixture.split, 'development', 'Unreviewed fixtures must not claim held-out status');
}
const requirements = new Map();
const spans = new Map();
for (const requirement of fixture.requirements) {
  assert.match(requirement.code, /^[A-Z][A-Z0-9-]{1,31}$/);
  assert.ok(!requirements.has(requirement.code), 'Duplicate requirement');
  assert.ok(!spans.has(requirement.span_id), 'Duplicate evidence span');
  assert.ok(requirement.quote.length > 0);
  const line = `${requirement.code}: ${requirement.quote}`;
  assert.equal(source.split(line).length - 1, 1, `Unresolved source: ${requirement.code}`);
  requirements.set(requirement.code, requirement);
  spans.set(requirement.span_id, requirement);
}
const ids = new Set();
const inputs = new Set();
const counts = Object.fromEntries([...labels].map(label => [label, 0]));
for (const item of fixture.cases) {
  assert.match(item.id, /^[A-Z][A-Z0-9-]{1,63}$/);
  assert.ok(!ids.has(item.id), `Duplicate case: ${item.id}`);
  ids.add(item.id);
  assert.ok(item.input_text.trim().length > 0);
  assert.ok(!inputs.has(item.input_text.trim()), `Duplicate input: ${item.id}`);
  inputs.add(item.input_text.trim());
  assert.ok(labels.has(item.expected_class), `Invalid label: ${item.id}`);
  counts[item.expected_class]++;
  assert.ok(item.notes.trim().length > 0, `Missing rationale: ${item.id}`);
  assert.ok(Array.isArray(item.relevant_requirement_codes));
  assert.ok(Array.isArray(item.gold_evidence_span_ids));
  for (const field of ['relevant_requirement_codes', 'gold_evidence_span_ids']) {
    assert.equal(new Set(item[field]).size, item[field].length, `Duplicate reference: ${item.id}`);
  }
  for (const code of item.relevant_requirement_codes) {
    assert.ok(requirements.has(code), `Unknown requirement: ${item.id}`);
  }
  for (const spanId of item.gold_evidence_span_ids) {
    assert.ok(spans.has(spanId), `Unknown evidence: ${item.id}`);
    assert.ok(item.relevant_requirement_codes.includes(spans.get(spanId).code),
      `Evidence outside relevant requirements: ${item.id}`);
  }
  if (['IN_SCOPE', 'CONFLICT', 'POTENTIAL_SCOPE_ADDITION'].includes(item.expected_class)) {
    assert.ok(item.gold_evidence_span_ids.length > 0, `Unsupported proposal: ${item.id}`);
  }
}
assert.ok(Object.values(counts).every(count => count > 0), 'All five labels must be represented');
console.log(`Validated ${ids.size} synthetic development cases and ${spans.size} source anchors.`);
console.log(JSON.stringify(counts));
console.log('Structural validation only; labels await human review. No model evaluation was run.');
