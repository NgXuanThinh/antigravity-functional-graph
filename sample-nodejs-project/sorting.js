/**
 * Default comparison function that handles numbers and strings.
 * @param {any} a 
 * @param {any} b 
 * @returns {number}
 */
const defaultCompare = (a, b) => {
    if (a < b) return -1;
    if (a > b) return 1;
    return 0;
};

/**
 * Partitions the array into two halves based on a pivot.
 * @param {any[]} arr 
 * @param {number} low 
 * @param {number} high 
 * @param {function} compare
 * @returns {number}
 */
function partition(arr, low, high, compare) {
    const pivot = arr[high];
    let i = low - 1;
    
    for (let j = low; j < high; j++) {
        if (compare(arr[j], pivot) < 0) {
            i++;
            [arr[i], arr[j]] = [arr[j], arr[i]];
        }
    }
    
    [arr[i + 1], arr[high]] = [arr[high], arr[i + 1]];
    return i + 1;
}

/**
 * Quicksort algorithm implementation.
 * @param {any[]} arr 
 * @param {number} [low=0] 
 * @param {number} [high=arr.length-1] 
 * @param {function} [compare=defaultCompare]
 * @returns {any[]}
 */
function quickSort(arr, low = 0, high = arr.length - 1, compare = defaultCompare) {
    if (low < high) {
        const pi = partition(arr, low, high, compare);
        
        quickSort(arr, low, pi - 1, compare);
        quickSort(arr, pi + 1, high, compare);
    }
    return arr;
}

module.exports = {
    quickSort
};
