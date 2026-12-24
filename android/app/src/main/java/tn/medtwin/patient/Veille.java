package tn.medtwin.patient;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.os.Build;
import android.os.IBinder;
import android.webkit.CookieManager;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;

/**
 * Garde le lien avec le serveur quand l'application est fermée, et fait sonner le téléphone.
 * Le serveur décide de tout (qui, quand, relances) : ici, on affiche et on retire.
 * Prototype : une version publiée passerait par Firebase, qui économise mieux la batterie.
 */
public class Veille extends Service {
    static final String LIEN = "lien";
    private static final int PERMANENTE = 1;
    private static final int BASE = 1000; // identifiant Android = BASE + identifiant du serveur
    private static final String CANAL_VEILLE = "veille", CANAL_URGENT = "urgent", CANAL_IMPORTANT = "important", CANAL_INFO = "info";

    private NotificationManager bureau;
    private volatile boolean active;
    private Thread boucle;

    /** Démarre la veille. Sans effet si elle tourne déjà. */
    static void demarrer(Context c) {
        c.startForegroundService(new Intent(c, Veille.class));
    }

    @Override
    public void onCreate() {
        super.onCreate();
        bureau = getSystemService(NotificationManager.class);
        canal(CANAL_VEILLE, R.string.canal_veille, NotificationManager.IMPORTANCE_MIN);
        canal(CANAL_URGENT, R.string.canal_urgent, NotificationManager.IMPORTANCE_HIGH);
        canal(CANAL_IMPORTANT, R.string.canal_important, NotificationManager.IMPORTANCE_HIGH);
        canal(CANAL_INFO, R.string.canal_info, NotificationManager.IMPORTANCE_DEFAULT);
    }

    /** Un canal par priorité : l'utilisateur règle chaque son dans Android. */
    private void canal(String id, int nom, int importance) {
        NotificationChannel c = new NotificationChannel(id, getString(nom), importance);
        c.setLockscreenVisibility(Notification.VISIBILITY_PRIVATE);
        c.setShowBadge(!CANAL_VEILLE.equals(id));
        if (CANAL_URGENT.equals(id)) {
            c.enableVibration(true);
            c.setVibrationPattern(new long[]{0, 500, 200, 500, 200, 900});
        }
        bureau.createNotificationChannel(c);
    }

    @Override
    public int onStartCommand(Intent intent, int drapeaux, int numero) {
        Notification n = new Notification.Builder(this, CANAL_VEILLE)
                .setSmallIcon(R.drawable.ic_notification)
                .setContentTitle(getString(R.string.veille))
                .setContentIntent(ouvrir("", 0))
                .setOngoing(true)
                .build();
        if (Build.VERSION.SDK_INT >= 34) {
            startForeground(PERMANENTE, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE);
        } else {
            startForeground(PERMANENTE, n);
        }
        if (boucle == null) {
            active = true;
            boucle = new Thread(this::veiller, "medtwin-veille");
            boucle.start();
        }
        return START_STICKY;
    }

    /** La boucle : demander, afficher, confirmer, recommencer. */
    private void veiller() {
        JSONArray recues = new JSONArray(), retirees = new JSONArray();
        boolean connecte = false;
        while (active) {
            long pause = 0;
            try {
                JSONObject r = demander(recues, retirees);
                recues = new JSONArray();
                retirees = new JSONArray();
                if (r == null) {
                    if (connecte) {
                        bureau.cancelAll(); // déconnexion : rien ne reste affiché pour la personne suivante
                    }
                    connecte = false;
                    pause = 4000;
                } else {
                    connecte = true;
                    afficher(r.getJSONArray("notifications"), recues);
                    JSONArray fini = r.getJSONArray("retirer");
                    for (int i = 0; i < fini.length(); i++) {
                        bureau.cancel(BASE + fini.getInt(i));
                        retirees.put(fini.getInt(i));
                    }
                }
            } catch (IOException | JSONException e) {
                pause = 5000; // serveur injoignable : on réessaie, et rien n'est perdu
            }
            if (pause > 0) {
                try {
                    Thread.sleep(pause);
                } catch (InterruptedException e) {
                    return;
                }
            }
        }
    }

    /** Attend jusqu'à 25 secondes côté serveur. Renvoie null si aucune session n'est ouverte. */
    private JSONObject demander(JSONArray recues, JSONArray retirees) throws IOException, JSONException {
        String serveur = MainActivity.serveur(this);
        String cookie = CookieManager.getInstance().getCookie(serveur);
        if (cookie == null || !cookie.contains("medtwin_session")) {
            return null;
        }
        HttpURLConnection c = (HttpURLConnection) new URL(serveur + "/api/notifications/telephone").openConnection();
        try {
            c.setRequestMethod("POST");
            c.setConnectTimeout(5000);
            c.setReadTimeout(35000);
            c.setDoOutput(true);
            c.setRequestProperty("Content-Type", "application/json");
            c.setRequestProperty("Cookie", cookie);
            JSONObject corps = new JSONObject().put("recues", recues).put("retirees", retirees);
            try (OutputStream s = c.getOutputStream()) {
                s.write(corps.toString().getBytes(StandardCharsets.UTF_8));
            }
            int code = c.getResponseCode();
            if (code == 401) {
                return null;
            }
            if (code != 200) {
                throw new IOException("Réponse " + code);
            }
            ByteArrayOutputStream lu = new ByteArrayOutputStream();
            try (InputStream e = c.getInputStream()) {
                byte[] bloc = new byte[4096];
                for (int n = e.read(bloc); n > 0; n = e.read(bloc)) {
                    lu.write(bloc, 0, n);
                }
            }
            return new JSONObject(new String(lu.toByteArray(), StandardCharsets.UTF_8));
        } finally {
            c.disconnect();
        }
    }

    /** Affiche les notifications reçues et note leurs numéros, pour les confirmer au serveur. */
    private void afficher(JSONArray liste, JSONArray recues) throws JSONException {
        for (int i = 0; i < liste.length(); i++) {
            JSONObject n = liste.getJSONObject(i);
            int id = n.getInt("id");
            String priorite = n.getString("priorite");
            boolean urgent = "urgent".equals(priorite);
            String canal = urgent ? CANAL_URGENT : "important".equals(priorite) ? CANAL_IMPORTANT : CANAL_INFO;
            // Écran verrouillé : ni nom, ni mesure.
            Notification publique = new Notification.Builder(this, canal)
                    .setSmallIcon(R.drawable.ic_notification)
                    .setContentTitle(n.getString("public"))
                    .setColor(getColor(R.color.nuit))
                    .build();
            Notification.Builder b = new Notification.Builder(this, canal)
                    .setSmallIcon(R.drawable.ic_notification)
                    .setContentTitle(n.getString("titre"))
                    .setContentText(n.getString("corps"))
                    .setStyle(new Notification.BigTextStyle().bigText(n.getString("corps")))
                    .setColor(getColor(urgent ? R.color.alerte : R.color.nuit))
                    .setVisibility(Notification.VISIBILITY_PRIVATE)
                    .setPublicVersion(publique)
                    .setCategory(urgent ? Notification.CATEGORY_ALARM : Notification.CATEGORY_MESSAGE)
                    .setContentIntent(ouvrir(n.getString("lien"), id))
                    .setAutoCancel(true);
            bureau.notify(BASE + id, b.build());
            JSONArray ids = n.getJSONArray("ids");
            for (int k = 0; k < ids.length(); k++) {
                recues.put(ids.getInt(k));
            }
        }
    }

    /** Ce qui s'ouvre quand on touche la notification. */
    private PendingIntent ouvrir(String lien, int id) {
        Intent i = new Intent(this, MainActivity.class).putExtra(LIEN, lien)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        return PendingIntent.getActivity(this, id, i, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }

    @Override
    public void onDestroy() {
        active = false;
        if (boucle != null) {
            boucle.interrupt();
        }
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }
}
