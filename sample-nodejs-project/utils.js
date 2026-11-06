/**
 * Greets a user with their name.
 * @param {string} name 
 * @returns {string}
 */
function greet(name) {
    return `Hello, ${name}! Welcome to the sample project.`;
}

/**
 * Adds two numbers together.
 * @param {number} a 
 * @param {number} b 
 * @returns {number}
 */
function calculateSum(a, b) {
    return a + b;
}

/**
 * Subtracts the second number from the first.
 * @param {number} a 
 * @param {number} b 
 * @returns {number}
 */
function subtract(a, b) {
    return a - b;
}

/**
 * Multiplies two numbers together.
 * @param {number} a 
 * @param {number} b 
 * @returns {number}
 */
function multiply(a, b) {
    return a * b;
}

/**
 * Divides the first number by the second.
 * @param {number} a 
 * @param {number} b 
 * @returns {number}
 */
function divide(a, b) {
    if (b === 0) {
        throw new Error('Division by zero');
    }
    return a / b;
}

/**
 * Returns the square of a number.
 * @param {number} a 
 * @returns {number}
 */
function square(a) {
    return a * a;
}

/**
 * Returns the result of a raised to the power of b.
 * @param {number} a 
 * @param {number} b 
 * @returns {number}
 */
function power(a, b) {
    return Math.pow(a, b);
}

/**
 * Tokenizes a mathematical expression.
 * @param {string} expression 
 * @returns {string[]}
 */
function tokenize(expression) {
    const tokens = [];
    let numberBuffer = '';
    
    for (let i = 0; i < expression.length; i++) {
        const char = expression[i];
        
        if (/\d|\./.test(char)) {
            numberBuffer += char;
        } else {
            if (numberBuffer.length > 0) {
                tokens.push(numberBuffer);
                numberBuffer = '';
            }
            
            if (/\s/.test(char)) {
                continue;
            }
            
            if (/[+\-*/^()]/.test(char)) {
                tokens.push(char);
            }
        }
    }
    
    if (numberBuffer.length > 0) {
        tokens.push(numberBuffer);
    }
    
    return tokens;
}

/**
 * Converts infix tokens to postfix (RPN) using Shunting-yard algorithm.
 * @param {string[]} tokens 
 * @returns {string[]}
 */
function infixToPostfix(tokens) {
    const outputQueue = [];
    const operatorStack = [];
    
    const operators = {
        '+': { precedence: 2, associativity: 'Left' },
        '-': { precedence: 2, associativity: 'Left' },
        '*': { precedence: 3, associativity: 'Left' },
        '/': { precedence: 3, associativity: 'Left' },
        '^': { precedence: 4, associativity: 'Right' }
    };
    
    for (const token of tokens) {
        if (!isNaN(parseFloat(token))) {
            outputQueue.push(token);
        } else if (token in operators) {
            const o1 = token;
            while (operatorStack.length > 0 && operatorStack[operatorStack.length - 1] !== '(') {
                const o2 = operatorStack[operatorStack.length - 1];
                if ((operators[o1].associativity === 'Left' && operators[o1].precedence <= operators[o2].precedence) ||
                    (operators[o1].associativity === 'Right' && operators[o1].precedence < operators[o2].precedence)) {
                    outputQueue.push(operatorStack.pop());
                } else {
                    break;
                }
            }
            operatorStack.push(o1);
        } else if (token === '(') {
            operatorStack.push(token);
        } else if (token === ')') {
            while (operatorStack.length > 0 && operatorStack[operatorStack.length - 1] !== '(') {
                outputQueue.push(operatorStack.pop());
            }
            operatorStack.pop(); // remove '('
        }
    }
    
    while (operatorStack.length > 0) {
        outputQueue.push(operatorStack.pop());
    }
    
    return outputQueue;
}

/**
 * Evaluates a postfix (RPN) expression.
 * @param {string[]} postfixTokens 
 * @returns {number}
 */
function evaluatePostfix(postfixTokens) {
    const stack = [];
    
    for (const token of postfixTokens) {
        if (!isNaN(parseFloat(token))) {
            stack.push(parseFloat(token));
        } else {
            const b = stack.pop();
            const a = stack.pop();
            
            switch (token) {
                case '+': stack.push(a + b); break;
                case '-': stack.push(a - b); break;
                case '*': stack.push(a * b); break;
                case '/': 
                    if (b === 0) throw new Error('Division by zero');
                    stack.push(a / b); 
                    break;
                case '^': stack.push(Math.pow(a, b)); break;
            }
        }
    }
    
    return stack[0];
}

/**
 * Parses and calculates a mathematical expression.
 * @param {string} expression 
 * @returns {number}
 */
function parseAndCalculate(expression) {
    const tokens = tokenize(expression);
    const postfix = infixToPostfix(tokens);
    return evaluatePostfix(postfix);
}

module.exports = {
    greet,
    calculateSum,
    subtract,
    multiply,
    divide,
    square,
    power,
    parseAndCalculate
};
