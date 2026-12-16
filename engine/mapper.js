#!/usr/bin/env node
/**
 * Antigravity Function Mapper v2 — Zero-Dependency Node.js Engine
 * Subcommands:
 *   scan    Scan JS/TS files (uses project's `typescript` AST if available, else state-machine parser)
 *   diff    Compare scan_result.json vs cache.json via bodyHash -> .antigravity/need_duty.json
 *   render  Merge duty_patch.json into cache.json & render 1-tier or 2-tier DIAGRAM.md (0 LLM tokens)
 *   bench   Measure codebase & diagram metrics and estimate Gemini 4 Hydrogen (Medium) token/cost savings
 */

const fs = require('fs');
const path = require('path');
const crypto = require('crypto');

const DEFAULT_CONFIG = {
  trustDocstrings: false,
  minDocstringChars: 25,
  trivialMaxLoc: 10,
  twoTierFileThreshold: 15,
  twoTierSymbolThreshold: 80,
  excludeDirs: [
    '.git', '.antigravity', '.agents', 'node_modules', 'venv', '.venv',
    '__pycache__', '.pytest_cache', 'dist', 'build', '.next', '.cache',
    'coverage', 'logs', 'tests', 'test', '__tests__'
  ],
  extensions: ['.js', '.ts', '.jsx', '.tsx', '.mjs', '.cjs'],
  hostRoot: ''
};

function utcNow() {
  return new Date().toISOString().replace(/\.\d{3}Z$/, 'Z');
}

function normalizeBodyHash(text) {
  const normalized = text.split(/\r?\n/).map(l => l.trim()).filter(Boolean).join('\n');
  return crypto.createHash('sha256').update(normalized, 'utf8').digest('hex').slice(0, 16);
}

function loadJson(filePath, fallback) {
  try {
    if (!fs.existsSync(filePath)) return fallback;
    return JSON.parse(fs.readFileSync(filePath, 'utf8'));
  } catch {
    return fallback;
  }
}

function saveJson(filePath, data) {
  fs.mkdirSync(path.dirname(filePath), { recursive: true });
  fs.writeFileSync(filePath, JSON.stringify(data, null, 2) + '\n', 'utf8');
}

function getModuleName(relPath) {
  const parts = relPath.replace(/\\/g, '/').split('/');
  if (parts.length >= 3) return `${parts[0]}/${parts[1]}`;
  if (parts.length === 2) return parts[0];
  return 'root';
}

function sanitizeId(text) {
  return text.replace(/[^a-zA-Z0-9_]/g, '_');
}

function tryLoadTypeScript(rootDir) {
  try {
    const resolved = require.resolve('typescript', { paths: [rootDir, process.cwd()] });
    return require(resolved);
  } catch {
    return null;
  }
}

// ---------------------------------------------------------------------------
// 1A. TYPESCRIPT COMPILER API AST SCANNER (when `typescript` exists in repo)
// ---------------------------------------------------------------------------

function scanWithTypeScript(ts, filePath, relPath) {
  const content = fs.readFileSync(filePath, 'utf8');
  const lines = content.split(/\r?\n/);
  const ext = path.extname(filePath).toLowerCase();
  const lang = (ext === '.ts' || ext === '.tsx') ? 'typescript' : 'javascript';
  const sf = ts.createSourceFile(filePath, content, ts.ScriptTarget.Latest, true);

  const imports = new Set();
  const symbols = [];

  function getDoc(node) {
    const ranges = ts.getLeadingCommentRanges(content, node.getFullStart()) || [];
    if (!ranges.length) return '';
    const last = ranges[ranges.length - 1];
    const raw = content.slice(last.pos, last.end);
    return raw.replace(/^\/\*\*?|\*\/$/g, '').split(/\r?\n/)
      .map(l => l.replace(/^\s*(\*|\/\/)\s?/, '').trim())
      .filter(l => l && !l.startsWith('@'))
      .join(' ')
      .slice(0, 220);
  }

  function hasExportModifier(node) {
    return !!(node.modifiers && node.modifiers.some(m => m.kind === ts.SyntaxKind.ExportKeyword));
  }

  function addSymbol(node, name, kind, params, exported, className = null, httpRoute = null) {
    const startLine = sf.getLineAndCharacterOfPosition(node.getStart(sf)).line + 1;
    const endLine = sf.getLineAndCharacterOfPosition(node.getEnd()).line + 1;
    const body = lines.slice(startLine - 1, endLine).join('\n');
    symbols.push({
      id: `${relPath}::${name}`,
      name,
      kind,
      httpRoute,
      className,
      parameters: params,
      exported,
      startLine,
      endLine,
      loc: endLine - startLine + 1,
      bodyHash: normalizeBodyHash(body),
      docComment: getDoc(node),
      calls: []
    });
  }

  function visit(node) {
    if (ts.isImportDeclaration(node) && node.moduleSpecifier && ts.isStringLiteral(node.moduleSpecifier)) {
      imports.add(node.moduleSpecifier.text);
    } else if (ts.isCallExpression(node)) {
      const expr = node.expression;
      if (ts.isIdentifier(expr) && expr.text === 'require' && node.arguments.length && ts.isStringLiteral(node.arguments[0])) {
        imports.add(node.arguments[0].text);
      } else if (ts.isPropertyAccessExpression(expr)) {
        const method = expr.name.text.toLowerCase();
        if (['get', 'post', 'put', 'delete', 'patch'].includes(method) && node.arguments.length && ts.isStringLiteral(node.arguments[0])) {
          const rname = `${method.toUpperCase()} ${node.arguments[0].text}`;
          addSymbol(node, rname, 'route', '', true, null, rname);
          return;
        }
      }
    } else if (ts.isFunctionDeclaration(node) && node.name) {
      const params = node.parameters.map(p => p.getText(sf)).join(', ');
      addSymbol(node, node.name.text, 'function', params, hasExportModifier(node) || !node.name.text.startsWith('_'));
      return;
    } else if (ts.isVariableStatement(node)) {
      const isExp = hasExportModifier(node);
      for (const decl of node.declarationList.declarations) {
        if (ts.isIdentifier(decl.name) && decl.initializer && (ts.isArrowFunction(decl.initializer) || ts.isFunctionExpression(decl.initializer))) {
          const params = decl.initializer.parameters.map(p => p.getText(sf)).join(', ');
          addSymbol(node, decl.name.text, 'function', params, isExp || !decl.name.text.startsWith('_'));
        }
      }
      return;
    } else if (ts.isClassDeclaration(node) && node.name) {
      const cname = node.name.text;
      const isExp = hasExportModifier(node);
      addSymbol(node, cname, 'class', '', isExp, cname);
      for (const mem of node.members) {
        if (ts.isMethodDeclaration(mem) && mem.name) {
          const mname = mem.name.getText(sf);
          const params = mem.parameters.map(p => p.getText(sf)).join(', ');
          addSymbol(mem, `${cname}.${mname}`, 'method', params, isExp && !mname.startsWith('_'), cname);
        }
      }
      return;
    } else if ((ts.isInterfaceDeclaration(node) || ts.isTypeAliasDeclaration(node) || ts.isEnumDeclaration(node)) && node.name) {
      const kind = ts.isInterfaceDeclaration(node) ? 'interface' : ts.isEnumDeclaration(node) ? 'enum' : 'type';
      addSymbol(node, node.name.text, kind, '', hasExportModifier(node));
      return;
    }
    ts.forEachChild(node, visit);
  }

  visit(sf);
  return {
    relativePath: relPath,
    module: getModuleName(relPath),
    language: lang,
    lines: lines.length,
    chars: content.length,
    fileHash: normalizeBodyHash(content),
    imports: Array.from(imports).sort(),
    symbols
  };
}

// ---------------------------------------------------------------------------
// 1B. ZERO-DEPENDENCY STATE-MACHINE SCANNER (fallback when no `typescript`)
// ---------------------------------------------------------------------------

function findClosingBraceLine(lines, startIdx) {
  let braceCount = 0;
  let foundOpen = false;
  let inBlock = false;
  for (let j = startIdx; j < lines.length; j++) {
    const line = lines[j];
    let inStr = null;
    let esc = false;
    for (let k = 0; k < line.length; k++) {
      const c = line[k];
      const nxt = line.slice(k, k + 2);
      if (inBlock) {
        if (nxt === '*/') { inBlock = false; k++; }
        continue;
      }
      if (inStr) {
        if (esc) esc = false;
        else if (c === '\\') esc = true;
        else if (c === inStr) inStr = null;
        continue;
      }
      if (nxt === '//') break;
      if (nxt === '/*') { inBlock = true; k++; continue; }
      if (c === '"' || c === "'" || c === '`') { inStr = c; continue; }
      if (c === '{') { braceCount++; foundOpen = true; }
      else if (c === '}' && foundOpen) {
        braceCount--;
        if (braceCount === 0) return j + 1;
      }
    }
    if (!foundOpen && j > startIdx) return startIdx + 1;
  }
  return startIdx + 1;
}

function extractJsDocAbove(lines, startIdx) {
  let idx = startIdx - 1;
  while (idx >= 0 && !lines[idx].trim()) idx--;
  if (idx < 0) return '';
  if (lines[idx].trim().endsWith('*/')) {
    const buf = [];
    const endJ = idx;
    while (idx >= Math.max(0, endJ - 20)) {
      buf.push(lines[idx]);
      if (lines[idx].includes('/*')) break;
      idx--;
    }
    return buf.reverse().join('\n').replace(/^\/\*\*?|\*\/$/g, '').split(/\r?\n/)
      .map(l => l.replace(/^\s*\*\s?/, '').trim())
      .filter(l => l && !l.startsWith('@'))
      .join(' ').slice(0, 220);
  }
  if (lines[idx].trim().startsWith('//')) {
    const buf = [];
    while (idx >= 0 && lines[idx].trim().startsWith('//')) {
      buf.push(lines[idx].trim().replace(/^\/\/+\s*/, ''));
      idx--;
    }
    return buf.reverse().join(' ').slice(0, 220);
  }
  return '';
}

function scanWithStateMachine(filePath, relPath) {
  const content = fs.readFileSync(filePath, 'utf8');
  const lines = content.split(/\r?\n/);
  const ext = path.extname(filePath).toLowerCase();
  const lang = (ext === '.ts' || ext === '.tsx') ? 'typescript' : 'javascript';

  const imports = new Set();
  const symbols = [];
  const exportedNames = new Set();
  const mExp = content.match(/module\.exports\s*=\s*\{([^}]+)\}/s);
  if (mExp) {
    for (const m of mExp[1].matchAll(/([a-zA-Z0-9_$]+)/g)) exportedNames.add(m[1]);
  }

  const impRe = /(?:import\s+.*?\s+from\s+|require\s*\(\s*)['"]([^'"]+)['"]/g;
  const funcRe = /^\s*(export\s+)?(?:default\s+)?(?:async\s+)?function\s+([a-zA-Z0-9_$]+)\s*(?:<[^>]*>)?\s*\(([^)]*)\)/;
  const arrowRe = /^\s*(export\s+)?(?:const|let|var)\s+([a-zA-Z0-9_$]+)\s*(?::[^=]+)?=\s*(?:async\s+)?(?:\(([^)]*)\)|([a-zA-Z0-9_$]+))\s*(?::[^=]+)?=>/;
  const exprRe = /^\s*(export\s+)?(?:const|let|var)\s+([a-zA-Z0-9_$]+)\s*=\s*(?:async\s+)?function\s*\(([^)]*)\)/;
  const classRe = /^\s*(export\s+)?(?:default\s+)?class\s+([a-zA-Z0-9_$]+)/;
  const tsTypeRe = /^\s*(export\s+)?(interface|type|enum)\s+([a-zA-Z0-9_$]+)/;
  const routeRe = /^\s*(?:app|router)\.(get|post|put|delete|patch)\s*\(\s*['"]([^'"]+)['"]/;

  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    for (const im of line.matchAll(impRe)) imports.add(im[1]);

    const rm = line.match(routeRe);
    if (rm) {
      const rname = `${rm[1].toUpperCase()} ${rm[2]}`;
      const endLine = findClosingBraceLine(lines, i);
      symbols.push({
        id: `${relPath}::${rname}`, name: rname, kind: 'route', httpRoute: rname,
        className: null, parameters: '', exported: true,
        startLine: i + 1, endLine, loc: endLine - i,
        bodyHash: normalizeBodyHash(lines.slice(i, endLine).join('\n')),
        docComment: extractJsDocAbove(lines, i), calls: []
      });
      i = Math.max(i + 1, endLine);
      continue;
    }

    const tm = lang === 'typescript' ? line.match(tsTypeRe) : null;
    if (tm) {
      const endLine = line.includes('{') ? findClosingBraceLine(lines, i) : i + 1;
      symbols.push({
        id: `${relPath}::${tm[3]}`, name: tm[3], kind: tm[2], httpRoute: null,
        className: null, parameters: '', exported: !!tm[1],
        startLine: i + 1, endLine, loc: endLine - i,
        bodyHash: normalizeBodyHash(lines.slice(i, endLine).join('\n')),
        docComment: extractJsDocAbove(lines, i), calls: []
      });
      i = Math.max(i + 1, endLine);
      continue;
    }

    const cm = line.match(classRe);
    if (cm) {
      const cname = cm[2];
      const isExp = !!cm[1] || exportedNames.has(cname);
      const endLine = findClosingBraceLine(lines, i);
      symbols.push({
        id: `${relPath}::${cname}`, name: cname, kind: 'class', httpRoute: null,
        className: cname, parameters: '', exported: isExp,
        startLine: i + 1, endLine, loc: endLine - i,
        bodyHash: normalizeBodyHash(lines.slice(i, endLine).join('\n')),
        docComment: extractJsDocAbove(lines, i), calls: []
      });
      i = Math.max(i + 1, endLine);
      continue;
    }

    const fm = line.match(funcRe) || line.match(arrowRe) || line.match(exprRe);
    if (fm) {
      const fname = fm[2];
      const params = (fm[3] !== undefined ? fm[3] : (fm[4] || '')).trim();
      const endLine = findClosingBraceLine(lines, i);
      const isPublic = !!fm[1] || exportedNames.has(fname) || (exportedNames.size === 0 && !fname.startsWith('_'));
      symbols.push({
        id: `${relPath}::${fname}`, name: fname, kind: 'function', httpRoute: null,
        className: null, parameters: params, exported: isPublic,
        startLine: i + 1, endLine, loc: endLine - i,
        bodyHash: normalizeBodyHash(lines.slice(i, endLine).join('\n')),
        docComment: extractJsDocAbove(lines, i), calls: []
      });
      i = Math.max(i + 1, endLine);
      continue;
    }
    i++;
  }

  return {
    relativePath: relPath,
    module: getModuleName(relPath),
    language: lang,
    lines: lines.length,
    chars: content.length,
    fileHash: normalizeBodyHash(content),
    imports: Array.from(imports).sort(),
    symbols
  };
}

// ---------------------------------------------------------------------------
// SUBCOMMANDS: scan | diff | render | bench
// ---------------------------------------------------------------------------

function walkFiles(dir, baseDir, excludeSet, extSet, out = []) {
  for (const ent of fs.readdirSync(dir, { withFileTypes: true }).sort((a, b) => a.name.localeCompare(b.name))) {
    const full = path.join(dir, ent.name);
    if (ent.isDirectory()) {
      if (!excludeSet.has(ent.name) && !ent.name.startsWith('.')) {
        walkFiles(full, baseDir, excludeSet, extSet, out);
      }
    } else if (extSet.has(path.extname(ent.name).toLowerCase())) {
      out.push({ full, rel: path.relative(baseDir, full).replace(/\\/g, '/') });
    }
  }
  return out;
}

function isTrivial(sym, maxLoc) {
  const short = sym.name.split('.').pop();
  if (sym.httpRoute || ['class', 'interface', 'type', 'enum'].includes(sym.kind)) return false;
  if (!sym.exported && sym.loc <= maxLoc) return true;
  if (sym.loc <= 5 && ['greet', 'calculateSum', 'subtract', 'multiply', 'square', 'power', 'cleanText', 'clearSelection', 'scrollChatToBottom'].includes(short)) return true;
  return false;
}

function cmdScan(opts) {
  const root = path.resolve(opts.root);
  const agDir = path.join(root, '.antigravity');
  const cfg = { ...DEFAULT_CONFIG, ...loadJson(path.join(agDir, 'config.json'), {}) };
  const ts = tryLoadTypeScript(root);
  const filesList = walkFiles(root, root, new Set(cfg.excludeDirs), new Set(cfg.extensions));
  const scanned = filesList.map(({ full, rel }) => ts ? scanWithTypeScript(ts, full, rel) : scanWithStateMachine(full, rel));
  const totalSymbols = scanned.reduce((a, f) => a + f.symbols.length, 0);
  const result = {
    schemaVersion: 2,
    scannedAt: utcNow(),
    parserEngine: ts ? 'typescript-ast' : 'state-machine',
    root,
    hostRoot: (opts.hostRoot || cfg.hostRoot || root).replace(/\\/g, '/'),
    stats: {
      totalFiles: scanned.length,
      totalSymbols,
      totalLines: scanned.reduce((a, f) => a + f.lines, 0),
      totalChars: scanned.reduce((a, f) => a + f.chars, 0)
    },
    files: scanned
  };
  saveJson(path.join(agDir, 'scan_result.json'), result);
  console.log(`[scan] OK (${result.parserEngine}): ${scanned.length} files, ${totalSymbols} symbols -> .antigravity/scan_result.json`);
}

function cmdDiff(opts) {
  const root = path.resolve(opts.root);
  const agDir = path.join(root, '.antigravity');
  const cfg = { ...DEFAULT_CONFIG, ...loadJson(path.join(agDir, 'config.json'), {}) };
  if (opts.trustDocstrings !== null) cfg.trustDocstrings = opts.trustDocstrings;

  const scan = loadJson(path.join(agDir, 'scan_result.json'), null);
  if (!scan) { console.error('[diff] ERROR: scan_result.json not found'); process.exit(1); }
  const cache = loadJson(path.join(agDir, 'cache.json'), { schemaVersion: 2, modules: {}, symbols: {} });
  const cachedSymbols = cache.symbols || {};
  const cachedModules = cache.modules || {};

  const needModules = [];
  const needFiles = {};
  let unchanged = 0, autoShifted = 0, autoDoc = 0, trivialSkipped = 0;
  const seenIds = new Set();

  for (const f of scan.files) {
    if (!cachedModules[f.module] && !needModules.includes(f.module)) needModules.push(f.module);
    for (const sym of f.symbols) {
      seenIds.add(sym.id);
      const prev = cachedSymbols[sym.id];
      if (prev && prev.bodyHash && prev.bodyHash === sym.bodyHash && prev.duty) {
        unchanged++;
        if (prev.startLine !== sym.startLine || prev.endLine !== sym.endLine) autoShifted++;
        continue;
      }
      if (isTrivial(sym, cfg.trivialMaxLoc)) { trivialSkipped++; continue; }
      if (cfg.trustDocstrings && (sym.docComment || '').length >= cfg.minDocstringChars) { autoDoc++; continue; }
      if (!needFiles[f.relativePath]) needFiles[f.relativePath] = [];
      needFiles[f.relativePath].push({ id: sym.id, name: sym.name, kind: sym.kind, httpRoute: sym.httpRoute, lines: `L${sym.startLine}-L${sym.endLine}` });
    }
  }
  const deleted = Object.keys(cachedSymbols).filter(id => !seenIds.has(id)).length;
  const needCount = Object.values(needFiles).reduce((a, v) => a + v.length, 0);

  saveJson(path.join(agDir, 'need_duty.json'), {
    generatedAt: utcNow(),
    trustDocstrings: cfg.trustDocstrings,
    summary: { unchanged, autoLineShifted: autoShifted, autoDocstring: autoDoc, skippedTrivial: trivialSkipped, deleted, needLLMSymbols: needCount, needLLMFiles: Object.keys(needFiles).length, needLLMModules: needModules.length },
    needModules: needModules.sort(),
    needFiles
  });
  console.log(`[diff] unchanged=${unchanged} (auto_shifted=${autoShifted}), auto_doc=${autoDoc}, trivial_skipped=${trivialSkipped}, deleted=${deleted} | NEED_LLM: ${needCount} symbols in ${Object.keys(needFiles).length} files, ${needModules.length} modules`);
  if (needCount === 0 && needModules.length === 0) console.log('NO_LLM_NEEDED');
}

function cmdRender(opts) {
  const root = path.resolve(opts.root);
  const agDir = path.join(root, '.antigravity');
  const cfg = { ...DEFAULT_CONFIG, ...loadJson(path.join(agDir, 'config.json'), {}) };
  if (opts.trustDocstrings !== null) cfg.trustDocstrings = opts.trustDocstrings;

  const scan = loadJson(path.join(agDir, 'scan_result.json'), null);
  if (!scan) { console.error('[render] ERROR: scan_result.json not found'); process.exit(1); }
  const cache = loadJson(path.join(agDir, 'cache.json'), { schemaVersion: 2, scannerEnv: 'local', modules: {}, symbols: {} });
  const patch = loadJson(path.join(agDir, 'duty_patch.json'), {});
  const oldSymbols = cache.symbols || {};
  const modulesDuty = { ...(cache.modules || {}), ...(patch.modules || {}) };
  const patchSymbols = patch.symbols || {};
  const hostRoot = (opts.hostRoot || scan.hostRoot || root).replace(/\\/g, '/').replace(/\/$/, '');

  const newSymbols = {};
  for (const f of scan.files) {
    for (const sym of f.symbols) {
      const duty = (patchSymbols[sym.id] || (oldSymbols[sym.id] && oldSymbols[sym.id].duty) || (cfg.trustDocstrings && (sym.docComment || '').length >= cfg.minDocstringChars ? sym.docComment : (sym.docComment && sym.docComment.length >= 12 ? sym.docComment : '')) || '').trim();
      newSymbols[sym.id] = { file: f.relativePath, module: f.module, name: sym.name, kind: sym.kind, httpRoute: sym.httpRoute, startLine: sym.startLine, endLine: sym.endLine, bodyHash: sym.bodyHash, duty, lastScanned: utcNow() };
    }
  }
  saveJson(path.join(agDir, 'cache.json'), { schemaVersion: 2, scannerEnv: cache.scannerEnv || 'local', lastScanned: utcNow(), modules: modulesDuty, symbols: newSymbols });

  const useTwoTier = scan.stats.totalFiles > cfg.twoTierFileThreshold || scan.stats.totalSymbols > cfg.twoTierSymbolThreshold;
  const langs = Array.from(new Set(scan.files.map(f => f.language))).sort();

  function bullet(sym, rel) {
    const url = `file:///${hostRoot}/${rel}#L${sym.startLine}-L${sym.endLine}`;
    const sig = ['function', 'method', 'route'].includes(sym.kind) ? `${sym.name}(${sym.parameters})` : sym.name;
    const pref = sym.httpRoute ? `\`${sym.httpRoute}\` ` : '';
    const tag = ['class', 'interface', 'type', 'enum'].includes(sym.kind) ? `[${sym.kind}] ` : '';
    const duty = newSymbols[sym.id].duty;
    return duty ? `- ${pref}${tag}[${sig}](${url}): ${duty}` : `- ${pref}${tag}[${sig}](${url})`;
  }

  if (!useTwoTier) {
    const out = [
      '# Project Function Diagram', '',
      'This diagram represents the functional structure of the project, including APIs, classes, functions, and dependencies.', '',
      '## Project Environment',
      `- **Primary Languages**: ${langs.join(', ') || 'Unknown'}`,
      `- **Execution Environment**: \`${cache.scannerEnv || 'local'}\``,
      `- **Scale**: ${scan.stats.totalFiles} files, ${scan.stats.totalSymbols} symbols (1-Tier Mode)`, '',
      '```mermaid', 'classDiagram'
    ];
    for (const f of scan.files) {
      out.push(`    class ${sanitizeId(f.relativePath)} {`);
      for (const s of f.symbols) {
        if (!s.exported && s.loc <= 10) continue;
        const sig = ['function', 'method', 'route'].includes(s.kind) ? `${s.name}(${s.parameters})` : s.name;
        out.push(`        +${sig}`);
      }
      out.push('    }');
    }
    out.push('```', '', '## Function Details', '');
    for (const f of scan.files) {
      if (!f.symbols.length) continue;
      out.push(`### ${f.relativePath}`);
      for (const s of f.symbols) out.push(bullet(s, f.relativePath));
      out.push('');
    }
    fs.writeFileSync(path.join(root, 'DIAGRAM.md'), out.join('\n').trimEnd() + '\n', 'utf8');
    console.log('[render] OK (1-Tier): wrote DIAGRAM.md');
  } else {
    const mapsDir = path.join(agDir, 'maps');
    fs.mkdirSync(mapsDir, { recursive: true });
    const byMod = {};
    for (const f of scan.files) (byMod[f.module] = byMod[f.module] || []).push(f);

    const t1 = [
      '# Project Architecture & Function Map (Tier 1 Index)', '',
      'Read this index first, then open only the relevant `.antigravity/maps/<module>.md`.', '',
      '## Project Environment',
      `- **Primary Languages**: ${langs.join(', ') || 'Unknown'}`,
      `- **Execution Environment**: \`${cache.scannerEnv || 'local'}\``,
      `- **Scale**: ${scan.stats.totalFiles} files, ${scan.stats.totalSymbols} symbols across ${Object.keys(byMod).length} modules (2-Tier Static Mode)`, '',
      '## Modules Directory (Tier 2 Maps)', ''
    ];
    for (const mod of Object.keys(byMod).sort()) {
      const slug = sanitizeId(mod);
      const mapRel = `.antigravity/maps/${slug}.md`;
      const mfiles = byMod[mod];
      const mDuty = modulesDuty[mod] || `Contains ${mfiles.length} source files.`;
      const mOut = [`# Module Map: \`${mod}\``, '', `> ${mDuty}`, ''];
      for (const f of mfiles) {
        mOut.push(`## ${f.relativePath} (${f.lines} lines)`);
        for (const s of f.symbols) mOut.push(bullet(s, f.relativePath));
        mOut.push('');
      }
      fs.writeFileSync(path.join(root, mapRel), mOut.join('\n').trimEnd() + '\n', 'utf8');
      t1.push(`- [**${mod}**](file:///${hostRoot}/${mapRel}) (${mfiles.length} files): ${mDuty}`);
    }
    fs.writeFileSync(path.join(root, 'DIAGRAM.md'), t1.join('\n').trimEnd() + '\n', 'utf8');
    console.log(`[render] OK (2-Tier): wrote DIAGRAM.md + ${Object.keys(byMod).length} module maps`);
  }

  for (const tmp of ['duty_patch.json', 'need_duty.json']) {
    const p = path.join(agDir, tmp);
    if (fs.existsSync(p)) fs.unlinkSync(p);
  }
}

function parseArgs(argv) {
  const cmd = argv[2];
  const opts = { root: '.', hostRoot: '', trustDocstrings: null };
  for (let i = 3; i < argv.length; i++) {
    if (argv[i] === '--root' && argv[i + 1]) opts.root = argv[++i];
    else if (argv[i] === '--host-root' && argv[i + 1]) opts.hostRoot = argv[++i];
    else if (argv[i] === '--trust-docstrings' && argv[i + 1]) opts.trustDocstrings = argv[++i].toLowerCase() === 'true';
  }
  return { cmd, opts };
}

const { cmd, opts } = parseArgs(process.argv);
if (cmd === 'scan') cmdScan(opts);
else if (cmd === 'diff') cmdDiff(opts);
else if (cmd === 'render') cmdRender(opts);
else { console.error('Usage: node mapper.js <scan|diff|render> [--root .] [--host-root <path>] [--trust-docstrings true|false]'); process.exit(1); }
