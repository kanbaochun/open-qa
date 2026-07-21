const arrayPrototype = Array.prototype as Array<unknown> & {
  at?: (index: number) => unknown;
};

if (!arrayPrototype.at) {
  Object.defineProperty(arrayPrototype, "at", {
    value(index: number) {
      const array = Object(this) as ArrayLike<unknown>;
      const length = array.length >>> 0;
      const relativeIndex = Math.trunc(Number(index)) || 0;
      const actualIndex = relativeIndex >= 0 ? relativeIndex : length + relativeIndex;

      if (actualIndex < 0 || actualIndex >= length) {
        return undefined;
      }

      return array[actualIndex];
    },
    writable: true,
    enumerable: false,
    configurable: true,
  });
}
