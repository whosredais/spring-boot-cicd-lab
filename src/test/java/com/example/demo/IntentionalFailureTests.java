package com.example.demo;

import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.assertEquals;

class IntentionalFailureTests {
    @Test
    void intentionalFailure() {
        assertEquals(1, 2, "Echec volontaire du lab : les jobs suivants doivent etre ignores.");
    }
}
