package app.audiobookwizarrd;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertNull;

import org.junit.Test;

public class AppLoginTest {
    private static final String CODE = "AbCdEfGhIjKlMnOpQrStUvWxYz012345";

    @Test public void liestServerCodeUndName() {
        AppLogin l = AppLogin.parse("abw://login?server=https%3A%2F%2Fabw.example.com&code=" + CODE + "&user=Max%20M");
        assertEquals("https://abw.example.com", l.server);
        assertEquals(CODE, l.code);
        assertEquals("Max M", l.user);
    }

    @Test public void ohneCodeNurDieAdresse() {
        AppLogin l = AppLogin.parse("abw://login?server=http%3A%2F%2F192.168.1.5%3A8790&user=Max");
        assertEquals("http://192.168.1.5:8790", l.server);
        assertNull(l.code);
        assertNull(l.user);  // ohne Code wird niemand angemeldet, also auch kein Name gezeigt
    }

    @Test public void unsichereAdressenNicht() {
        assertNull(AppLogin.parse("abw://login?server=http%3A%2F%2Fabw.example.com&code=" + CODE));  // HTTP nur im Heimnetz
        assertNull(AppLogin.parse("abw://login?server=https%3A%2F%2Fa%40evil.example&code=" + CODE));
        assertNull(AppLogin.parse("abw://login?server=https%3A%2F%2Fabw.example.com%2Fpfad&code=" + CODE));
        assertNull(AppLogin.parse("abw://login?server=javascript%3Aalert(1)"));
        assertNull(AppLogin.parse("abw://other?server=https%3A%2F%2Fabw.example.com"));
        assertNull(AppLogin.parse("https://login?server=https%3A%2F%2Fabw.example.com"));
        assertNull(AppLogin.parse("abw://login?code=" + CODE));
    }

    @Test public void kaputterCodeWirdIgnoriert() {
        AppLogin l = AppLogin.parse("abw://login?server=https%3A%2F%2Fabw.example.com&code=kurz&user=Max");
        assertEquals("https://abw.example.com", l.server);
        assertNull(l.code);
    }
}
