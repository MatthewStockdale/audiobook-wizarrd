package app.audiobookwizarrd;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import org.junit.Test;

public class NotifierTest {
    @Test public void geraetename_wie_auf_dem_server() {
        // Gleicher Hash wie push._app_endpoint im Backend (SHA-256 des Schlüssels)
        StringBuilder token = new StringBuilder();
        for (int i = 0; i < 40; i++) token.append('a');
        assertEquals("app:e33cdf9c7f7120b98e8c78408953e07f2ecd183006b5606df349b4c212acf43e", Notifier.endpointFor(token.toString()));
    }

    @Test public void nur_eigene_pfade() {
        assertTrue(Notifier.safePath("/serie/12"));
        assertTrue(Notifier.safePath("/benachrichtigungen"));
        assertTrue(Notifier.safePath("/autor/m%C3%BCller"));
        assertFalse(Notifier.safePath(null));
        assertFalse(Notifier.safePath("serie/12"));
        assertFalse(Notifier.safePath("//fremd.example/x"));
        assertFalse(Notifier.safePath("/x\\y"));
        assertFalse(Notifier.safePath("/autor/müller"));
        assertFalse(Notifier.safePath("javascript:alert(1)"));
    }
}
