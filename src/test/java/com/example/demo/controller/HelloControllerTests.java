package com.example.demo.controller;

import org.junit.jupiter.api.Test;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.content;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

class HelloControllerTests {
    @Test
    void returnsExpectedGreeting() {
        assertEquals("Hello from Spring Boot!", new HelloController().hello());
    }

    @Test
    void exposesHelloOverHttp() throws Exception {
        MockMvc mvc = MockMvcBuilders.standaloneSetup(new HelloController()).build();
        mvc.perform(get("/hello"))
            .andExpect(status().isOk())
            .andExpect(content().string("Hello from Spring Boot!"));
    }

    @Test
    void rejectsUnknownRoute() throws Exception {
        MockMvc mvc = MockMvcBuilders.standaloneSetup(new HelloController()).build();
        mvc.perform(get("/missing")).andExpect(status().isNotFound());
    }
}
