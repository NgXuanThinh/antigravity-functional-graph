const fs = require('fs');
const path = require('path');

function getJsFiles(dir, baseDir) {
    let results = [];
    const list = fs.readdirSync(dir);
    list.forEach(file => {
        const fullPath = path.join(dir, file);
        const stat = fs.statSync(fullPath);
        if (stat && stat.isDirectory()) {
            if (file !== 'node_modules' && file !== '.antigravity' && file !== '.git' && file !== '.agents') {
                results = results.concat(getJsFiles(fullPath, baseDir));
            }
        } else if (file.endsWith('.js')) {
            results.push(path.relative(baseDir, fullPath).replace(/\\/g, '/'));
        }
    });
    return results;
}

function parseFile(relativePath, baseDir) {
    const fullPath = path.join(baseDir, relativePath);
    const content = fs.readFileSync(fullPath, 'utf8');
    const lines = content.split(/\r?\n/);
    
    const functions = [];
    const imports = [];
    
    // Parse imports using regex
    // e.g. require('./utils') or require("../something") or import x from './y'
    const generalRequireRegex = /require\(['"]([^'"]+)['"]\)/g;
    
    let match;
    while ((match = generalRequireRegex.exec(content)) !== null) {
        let importPath = match[1];
        if (importPath.startsWith('.')) {
            // resolve relative to the current file
            const dirOfFile = path.dirname(relativePath);
            let resolved = path.join(dirOfFile, importPath);
            // Append .js if not present
            if (!resolved.endsWith('.js')) {
                resolved += '.js';
            }
            resolved = resolved.replace(/\\/g, '/');
            imports.push(resolved);
        }
    }
    
    const importRegex = /import\s+.*\s+from\s+['"]([^'"]+)['"]/g;
    while ((match = importRegex.exec(content)) !== null) {
        let importPath = match[1];
        if (importPath.startsWith('.')) {
            const dirOfFile = path.dirname(relativePath);
            let resolved = path.join(dirOfFile, importPath);
            if (!resolved.endsWith('.js')) {
                resolved += '.js';
            }
            resolved = resolved.replace(/\\/g, '/');
            imports.push(resolved);
        }
    }
    
    const uniqueImports = Array.from(new Set(imports));
    
    // Parse function headers
    const funcDeclRegex = /(?:async\s+)?function\s+(\w+)\s*\(([^)]*)\)/;
    const arrowFuncRegex = /(?:const|let|var)\s+(\w+)\s*=\s*(?:\(([^)]*)\)|(\w+))\s*=>/;
    const funcExprRegex = /(?:const|let|var)\s+(\w+)\s*=\s*(?:async\s+)?function\s*\(([^)]*)\)/;
    
    for (let l = 0; l < lines.length; l++) {
        const line = lines[l];
        const lineIndex = l + 1;
        
        let match = funcDeclRegex.exec(line) || arrowFuncRegex.exec(line) || funcExprRegex.exec(line);
        if (match) {
            const name = match[1];
            const params = (match[2] !== undefined ? match[2] : match[3] || '').trim();
            
            // Find matching closing brace
            let braceCount = 0;
            let foundFirstBrace = false;
            let endLine = lineIndex;
            
            let searchIndex = content.indexOf(line);
            if (searchIndex !== -1) {
                let charIdx = searchIndex;
                let currLine = lineIndex;
                let c_inLineComment = false;
                let c_inBlockComment = false;
                let c_inString = null;
                let c_escape = false;
                
                while (charIdx < content.length) {
                    const c = content[charIdx];
                    const next2 = content.substr(charIdx, 2);
                    
                    if (c === '\n') {
                        currLine++;
                        c_inLineComment = false;
                    }
                    
                    if (c_escape) {
                        c_escape = false;
                    } else if (c_inLineComment) {
                        // wait for newline
                    } else if (c_inBlockComment) {
                        if (next2 === '*/') {
                            c_inBlockComment = false;
                            charIdx++;
                        }
                    } else if (c_inString) {
                        if (c === '\\') {
                            c_escape = true;
                        } else if (c === c_inString) {
                            c_inString = null;
                        }
                    } else {
                        if (next2 === '//') {
                            c_inLineComment = true;
                            charIdx++;
                        } else if (next2 === '/*') {
                            c_inBlockComment = true;
                            charIdx++;
                        } else if (c === '"' || c === "'" || c === '`') {
                            c_inString = c;
                        } else if (c === '{') {
                            braceCount++;
                            foundFirstBrace = true;
                        } else if (c === '}') {
                            if (foundFirstBrace) {
                                braceCount--;
                                if (braceCount === 0) {
                                    endLine = currLine;
                                    break;
                                }
                            }
                        }
                    }
                    charIdx++;
                }
            }
            
            functions.push({
                name,
                parameters: params,
                startLine: lineIndex,
                endLine: endLine
            });
        }
    }
    
    return {
        functions,
        imports: uniqueImports
    };
}

function main() {
    const baseDir = process.cwd();
    const files = getJsFiles(baseDir, baseDir);
    const result = { files: {} };
    
    files.forEach(file => {
        result.files[file] = parseFile(file, baseDir);
    });
    
    const outputDir = path.join(baseDir, '.antigravity');
    if (!fs.existsSync(outputDir)) {
        fs.mkdirSync(outputDir, { recursive: true });
    }
    
    fs.writeFileSync(
        path.join(outputDir, 'scan_result.json'),
        JSON.stringify(result, null, 2),
        'utf8'
    );
    console.log('Scan completed. Output saved to .antigravity/scan_result.json');
}

main();
