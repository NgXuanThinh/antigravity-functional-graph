const { greet, calculateSum, subtract, multiply, divide, square, power, parseAndCalculate } = require('./utils');
const { quickSort } = require('./sorting');

/**
 * Main function to run the sample project logic.
 * @param {string} name 
 */
function main(name) {
    console.log(greet(name));
    
    // Check if an expression is provided as a command line argument
    const args = process.argv.slice(2);
    if (args.length > 0) {
        const expression = args.join(' ');
        try {
            const result = parseAndCalculate(expression);
            console.log(`Expression: ${expression}`);
            console.log(`Result: ${result}`);
        } catch (error) {
            console.error(`Error calculating expression: ${error.message}`);
        }
        return;
    }

    const a = 20;
    const b = 10;
    
    console.log(`Sum of ${a} and ${b}: ${calculateSum(a, b)}`);
    console.log(`Subtraction of ${b} from ${a}: ${subtract(a, b)}`);
    console.log(`Multiplication of ${a} and ${b}: ${multiply(a, b)}`);
    console.log(`Division of ${a} by ${b}: ${divide(a, b)}`);
    console.log(`Square of ${b}: ${square(b)}`);
    console.log(`${a} raised to the power of 2: ${power(a, 2)}`);
    
    // Demo of new expression parser
    const demoExpr = "3 + 5 * (2 - 8)";
    console.log(`Demo Expression: ${demoExpr} = ${parseAndCalculate(demoExpr)}`);

    // Demo of new sorting algorithm
    const unsortedArray = [34, 7, 23, 32, 5, 62];
    console.log(`Unsorted Array: [${unsortedArray}]`);
    const sortedArray = quickSort([...unsortedArray]);
    console.log(`Sorted Array (Quicksort): [${sortedArray}]`);
}

main('Antigravity User');
