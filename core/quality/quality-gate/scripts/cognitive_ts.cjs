// Cognitive complexity per function of TypeScript and JavaScript, on the tree of the project's own compiler.
// Called by cognitive.py: node cognitive_ts.cjs <folder of the typescript package>
//   stdin  [{"path": "a.ts", "text": "..."}]    stdout  [{"functions": [{name, line, end, score}]} | {"error": "3, message"}]
// Exit 3: this typescript has no parser API this script knows (the message says so).
// What adds a point, and where the count of the quality server departs from the paper: ../references/cognitive.md
'use strict';
const ts = require(process.argv[2]);
if (typeof ts.createSourceFile !== 'function' || !ts.SyntaxKind) {
  console.error(`typescript ${ts.version || ''} has no createSourceFile`);
  process.exit(3);
}
const K = ts.SyntaxKind;
const WRAPPERS = new Set([K.ParenthesizedExpression, K.AsExpression, K.NonNullExpression, K.SatisfiesExpression,
  K.TypeAssertionExpression]);
const LOGICAL = new Set([K.AmpersandAmpersandToken, K.BarBarToken, K.QuestionQuestionToken]);

const measured = (n) => ts.isFunctionLike(n) && Boolean(n.body);
const isLogical = (n) => ts.isBinaryExpression(n) && LOGICAL.has(n.operatorToken.kind);
function inside(n) {
  while (WRAPPERS.has(n.kind)) n = n.expression;
  return n;
}
function outside(n) {
  while (WRAPPERS.has(n.kind)) n = n.parent;
  return n;
}

/** The logical nodes of one expression, left to right, through parentheses and type wrappers. */
function sequence(node) {
  const n = inside(node);
  return isLogical(n) ? [...sequence(n.left), n, ...sequence(n.right)] : [];
}

/** `{open && <Panel/>}`: a short circuit that decides what renders is not counted, unless it mixes operators. */
function rendersOnly(root, nodes) {
  if (outside(root.parent).kind !== K.JsxExpression) return false;
  const leaves = nodes.flatMap((n) => [inside(n.left), inside(n.right)]);
  return nodes.every((n) => n.operatorToken.kind === root.operatorToken.kind)
    && !leaves.some((n) => ts.isConditionalExpression(n));
}

function score(fn) {
  let total = 0;
  const seen = new Set();

  function logical(root) {
    const nodes = sequence(root);
    nodes.forEach((n) => seen.add(n));
    if (rendersOnly(root, nodes)) return;
    nodes.forEach((n, i) => {
      const kind = n.operatorToken.kind;
      const starts = i === 0 || nodes[i - 1].operatorToken.kind !== kind;
      if (starts && kind === K.AmpersandAmpersandToken) total += 1; // || and ?? give a default: no point
    });
  }

  function ifChain(node, nest) {
    walk(node.expression, nest);
    walk(node.thenStatement, nest + 1);
    const other = node.elseStatement;
    if (!other) return;
    total += 1;
    if (ts.isIfStatement(other)) ifChain(other, nest);
    else walk(other, nest + 1);
  }

  function walk(node, nest) {
    if (measured(node)) return; // a nested function is measured apart
    if (isLogical(node) && !seen.has(node)) logical(node);
    if (ts.isIfStatement(node)) {
      total += 1 + nest;
      return ifChain(node, nest);
    }
    let body = () => nest;
    if (ts.isIterationStatement(node, false)) body = (c) => (c === node.statement ? nest + 1 : nest);
    else if (ts.isCatchClause(node)) body = (c) => (c === node.block ? nest + 1 : nest);
    else if (ts.isSwitchStatement(node)) body = (c) => (c === node.caseBlock ? nest + 1 : nest);
    else if (ts.isConditionalExpression(node)) body = (c) => (c === node.condition ? nest : nest + 1);
    else if (ts.isBreakOrContinueStatement(node)) {
      if (node.label) total += 1;
      return;
    } else return ts.forEachChild(node, (c) => { walk(c, nest); });
    total += 1 + nest;
    ts.forEachChild(node, (c) => { walk(c, body(c)); });
  }

  fn.parameters.forEach((p) => walk(p, 0));
  walk(fn.body, 0);
  return total;
}

const oneLine = (n) => n.getText().replace(/\s+/g, ' ').slice(0, 60);

function nameOf(fn) {
  if (ts.isConstructorDeclaration(fn)) return 'constructor';
  if (fn.name) return oneLine(fn.name);
  const p = outside(fn.parent);
  if (ts.isVariableDeclaration(p) || ts.isPropertyAssignment(p) || ts.isPropertyDeclaration(p)) return oneLine(p.name);
  if (ts.isBinaryExpression(p) && p.operatorToken.kind === K.EqualsToken) return oneLine(p.left);
  if (ts.isCallExpression(p) || ts.isNewExpression(p)) {
    const holder = outside(p.parent);
    return ts.isVariableDeclaration(holder) ? oneLine(holder.name) : `${oneLine(p.expression)} callback`;
  }
  if (ts.isJsxExpression(p) && ts.isJsxAttribute(p.parent)) return oneLine(p.parent.name);
  return '<anonymous>';
}

function measure({ path, text }) {
  const kind = /\.[jt]sx$/.test(path) ? ts.ScriptKind.TSX : /\.[cm]?js$/.test(path) ? ts.ScriptKind.JS : ts.ScriptKind.TS;
  const file = ts.createSourceFile(path, text, ts.ScriptTarget.Latest, true, kind);
  const lineOf = (at) => file.getLineAndCharacterOfPosition(at).line + 1;
  if (!Array.isArray(file.parseDiagnostics)) return { error: '1, this typescript does not say whether the file parsed' };
  if (file.parseDiagnostics.length) {
    const d = file.parseDiagnostics[0];
    return { error: `${lineOf(d.start)}, ${ts.flattenDiagnosticMessageText(d.messageText, ' ')}` };
  }
  const functions = [];
  (function visit(node, holders) {
    let inner = holders;
    if (measured(node)) {
      inner = [...holders, nameOf(node)];
      functions.push({ name: inner.join('.'), line: lineOf(node.getStart()), end: lineOf(node.end), score: score(node) });
    } else if (ts.isClassLike(node) && node.name) inner = [...holders, node.name.text];
    ts.forEachChild(node, (c) => { visit(c, inner); });
  })(file, []);
  return { functions };
}

process.stdout.write(JSON.stringify(JSON.parse(require('fs').readFileSync(0, 'utf8')).map(measure)));
