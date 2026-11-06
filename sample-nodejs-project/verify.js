const { parseAndCalculate } = require('./utils');

const testCases = [
    { expr: "1 + 1", expected: 2 },
    { expr: "10 - 5", expected: 5 },
    { expr: "3 * 4", expected: 12 },
    { expr: "20 / 4", expected: 5 },
    { expr: "2 + 3 * 4", expected: 14 },
    { expr: "(2 + 3) * 4", expected: 20 },
    { expr: "2 ^ 3", expected: 8 },
    { expr: "2 ^ 3 ^ 2", expected: 512 }, // Right associativity: 2^(3^2) = 2^9 = 512
    { expr: "10 + 2 * 3 - 4 / 2", expected: 14 },
    { expr: "3.5 * 2", expected: 7 },
    { expr: "((1 + 2) * (3 + 4)) / 7", expected: 3 }
];

let passed = 0;
testCases.forEach(({ expr, expected }) => {
    try {
        const result = parseAndCalculate(expr);
        if (result === expected) {
            console.log(`PASS: "${expr}" = ${result}`);
            passed++;
        } else {
            console.error(`FAIL: "${expr}" expected ${expected}, but got ${result}`);
        }
    } catch (error) {
        console.error(`ERROR: "${expr}" threw ${error.message}`);
    }
});

console.log(`\nResults: ${passed}/${testCases.length} passed.`);
if (passed === testCases.length) {
    process.exit(0);
} else {
    process.exit(1);
}
