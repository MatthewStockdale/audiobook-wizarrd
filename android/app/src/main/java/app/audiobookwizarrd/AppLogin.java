package app.audiobookwizarrd;

import java.net.URI;
import java.net.URLDecoder;
import java.nio.charset.StandardCharsets;

/** Link «In der App anmelden» von der Anleitungsseite: abw://login?server=https://…&code=…&user=…
 *  Der Code gilt beim Server einmal und kurz; die App fragt vor dem Anmelden mit Server und Konto nach. */
final class AppLogin {
    final String server, code, user;

    private AppLogin(String server, String code, String user) { this.server = server; this.code = code; this.user = user; }

    /** null, wenn der Link nicht passt oder die Serveradresse nicht erlaubt ist. */
    static AppLogin parse(String link) {
        if (link == null || link.length() > 2048) return null;
        try {
            URI u = new URI(link);
            if (!"abw".equalsIgnoreCase(u.getScheme()) || !"login".equalsIgnoreCase(u.getHost())) return null;
            String server = null, code = null, user = null;
            String query = u.getRawQuery();
            for (String part : query == null ? new String[0] : query.split("&")) {
                int eq = part.indexOf('=');
                if (eq <= 0) continue;
                String key = part.substring(0, eq), value = URLDecoder.decode(part.substring(eq + 1), StandardCharsets.UTF_8.name());
                if ("server".equals(key)) server = origin(value);
                else if ("code".equals(key)) code = value.matches("[A-Za-z0-9_-]{16,128}") ? value : null;
                else if ("user".equals(key)) user = value.replaceAll("\\p{Cntrl}", "").trim();
            }
            if (server == null) return null;
            if (user != null && (user.isEmpty() || user.length() > 60)) user = null;
            return new AppLogin(server, code, code == null ? null : user);
        } catch (Exception e) { return null; }
    }

    /** Wie bei der Eingabe von Hand: HTTPS, HTTP nur für private Adressen, ohne Benutzerangaben oder Pfad. */
    static String origin(String text) {
        try {
            URI u = new URI(text.trim());
            String scheme = u.getScheme() == null ? "" : u.getScheme().toLowerCase(java.util.Locale.ROOT);
            String host = u.getHost();
            if (host == null || u.getRawUserInfo() != null || !("https".equals(scheme) || "http".equals(scheme))) return null;
            if (u.getRawPath() != null && !u.getRawPath().isEmpty() && !"/".equals(u.getRawPath())) return null;
            if ("http".equals(scheme) && !privateHost(host)) return null;
            return scheme + "://" + host.toLowerCase(java.util.Locale.ROOT) + (u.getPort() == -1 ? "" : ":" + u.getPort());
        } catch (Exception e) { return null; }
    }

    private static boolean privateHost(String host) {
        if ("localhost".equalsIgnoreCase(host)) return true;
        String[] p = host.split("\\.", -1);
        if (p.length != 4) return false;
        int[] n = new int[4];
        for (int i = 0; i < 4; i++) {
            if (!p[i].matches("[0-9]{1,3}")) return false;
            n[i] = Integer.parseInt(p[i]);
            if (n[i] > 255) return false;
        }
        return n[0] == 10 || n[0] == 192 && n[1] == 168 || n[0] == 172 && n[1] >= 16 && n[1] <= 31;
    }
}
