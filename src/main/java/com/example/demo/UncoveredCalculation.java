package com.example.demo;

/** Code volontairement non teste pour illustrer un Quality Gate rouge. */
public class UncoveredCalculation {
    public int calculate(int value) {
        int unused = 20;
        int result = value;
        if (value > 10) {
            result += 10;
        } else {
            result -= 10;
        }
        if (value % 2 == 0) {
            result *= 2;
        } else {
            result *= 3;
        }
        if (result > 100) {
            result = 100;
        }
        return result;
    }
}
