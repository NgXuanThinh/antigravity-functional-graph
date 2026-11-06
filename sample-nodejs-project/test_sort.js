const { quickSort } = require('./sorting');

const testCases = [
    { name: "Numbers ascending (default)", input: [3, 1, 4, 1, 5, 9, 2, 6, 5, 3, 5], expected: [1, 1, 2, 3, 3, 4, 5, 5, 5, 6, 9] },
    { name: "Numbers descending", input: [1, 5, 2, 8, 3], compare: (a, b) => b - a, expected: [8, 5, 3, 2, 1] },
    { 
        name: "Custom Objects (by age)", 
        input: [
            { name: 'Alice', age: 30 },
            { name: 'Bob', age: 25 },
            { name: 'Charlie', age: 35 }
        ], 
        compare: (a, b) => a.age - b.age, 
        expected: [
            { name: 'Bob', age: 25 },
            { name: 'Alice', age: 30 },
            { name: 'Charlie', age: 35 }
        ] 
    },
    { 
        name: "Custom Objects (by name length)", 
        input: [
            { name: 'Alexander' },
            { name: 'Bo' },
            { name: 'Charles' }
        ], 
        compare: (a, b) => a.name.length - b.name.length, 
        expected: [
            { name: 'Bo' },
            { name: 'Charles' },
            { name: 'Alexander' }
        ] 
    },
    { name: "Empty array", input: [], expected: [] },
    { name: "Single element", input: [1], expected: [1] }
];

let passed = 0;
testCases.forEach(({ name, input, compare, expected }, index) => {
    const result = quickSort([...input], 0, input.length - 1, compare);
    if (JSON.stringify(result) === JSON.stringify(expected)) {
        console.log(`PASS: Test ${index + 1} for [${input}]`);
        passed++;
    } else {
        console.error(`FAIL: Test ${index + 1} for [${input}] expected [${expected}], but got [${result}]`);
    }
});

console.log(`\nResults: ${passed}/${testCases.length} passed.`);
if (passed === testCases.length) {
    process.exit(0);
} else {
    process.exit(1);
}
