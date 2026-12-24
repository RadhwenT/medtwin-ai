package tn.medtwin.patient;

import android.Manifest;
import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.AlertDialog;
import android.app.DownloadManager;
import android.content.ActivityNotFoundException;
import android.content.BroadcastReceiver;
import android.content.ClipData;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.view.WindowInsets;
import android.webkit.CookieManager;
import android.webkit.URLUtil;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;

/**
 * Application hybride : une coque Android qui affiche l'espace du patient ou du médecin.
 * Elle ne garde aucune donnée de santé, seulement l'adresse du serveur et le cookie de session.
 */
public class MainActivity extends Activity {
    private WebView web;
    private LinearLayout panne;
    private boolean echec;
    private final Runnable reessayer = this::relancer;
    private long rapport = -1; // numéro du téléchargement en cours

    /** Le rapport est arrivé : on propose de l'envoyer, par exemple au nouveau médecin. */
    private final BroadcastReceiver rapportPret = new BroadcastReceiver() {
        @Override
        public void onReceive(Context c, Intent recu) {
            if (rapport == -1 || recu.getLongExtra(DownloadManager.EXTRA_DOWNLOAD_ID, -1) != rapport) {
                return;
            }
            Uri fichier = ((DownloadManager) getSystemService(DOWNLOAD_SERVICE)).getUriForDownloadedFile(rapport);
            rapport = -1;
            if (fichier == null) {
                Toast.makeText(MainActivity.this, R.string.rapport_echec, Toast.LENGTH_LONG).show();
                return;
            }
            Intent envoi = new Intent(Intent.ACTION_SEND);
            envoi.setType("application/pdf");
            envoi.putExtra(Intent.EXTRA_STREAM, fichier);
            envoi.setClipData(ClipData.newRawUri("", fichier));
            envoi.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            try {
                startActivity(Intent.createChooser(envoi, getString(R.string.rapport_envoyer)));
            } catch (RuntimeException e) { // le fichier reste dans les téléchargements
                Toast.makeText(MainActivity.this, R.string.rapport_enregistre, Toast.LENGTH_LONG).show();
            }
        }
    };

    @Override
    protected void onCreate(Bundle etat) {
        super.onCreate(etat);
        FrameLayout racine = new FrameLayout(this);
        racine.setBackgroundResource(R.color.nuit);
        creerWeb();
        creerPanne();
        racine.addView(web);
        racine.addView(panne);
        setContentView(racine);
        // Depuis Android 15, l'app passe sous les barres du système : on décale le contenu.
        if (Build.VERSION.SDK_INT >= 30) {
            getWindow().setDecorFitsSystemWindows(false);
            racine.setOnApplyWindowInsetsListener((vue, marges) -> {
                android.graphics.Insets m = marges.getInsets(
                        WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                vue.setPadding(m.left, m.top, m.right, m.bottom);
                return WindowInsets.CONSUMED;
            });
        }
        ouvrir(getIntent());
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, 1);
        }
        Veille.demarrer(this);
        IntentFilter fin = new IntentFilter(DownloadManager.ACTION_DOWNLOAD_COMPLETE);
        if (Build.VERSION.SDK_INT >= 33) {
            registerReceiver(rapportPret, fin, Context.RECEIVER_EXPORTED); // le message vient du système
        } else {
            registerReceiver(rapportPret, fin);
        }
    }

    /** Une notification touchée ouvre directement le bon écran. */
    private void ouvrir(Intent demande) {
        String lien = demande.getStringExtra(Veille.LIEN);
        echec = false;
        web.loadUrl(serveur(this) + (lien == null || lien.isEmpty() ? "" : "/#" + lien));
        web.removeCallbacks(reessayer);
        web.postDelayed(reessayer, 8000);
    }

    @Override
    protected void onNewIntent(Intent demande) {
        super.onNewIntent(demande);
        String lien = demande.getStringExtra(Veille.LIEN);
        if (echec || web.getUrl() == null) {
            ouvrir(demande);
        } else if (lien != null && lien.matches("[a-z]+=[0-9]+")) { // déjà ouverte : on change d'écran sans recharger
            web.evaluateJavascript("location.hash='" + lien + "'", null);
        }
    }

    /** Prépare la page web de MedTwin, limitée à notre serveur. */
    @SuppressLint("SetJavaScriptEnabled") // nécessaire à React ; seul notre serveur est affiché
    private void creerWeb() {
        web = new WebView(this);
        web.setBackgroundColor(Color.WHITE);
        WebSettings r = web.getSettings();
        r.setJavaScriptEnabled(true);
        r.setAllowFileAccess(false);
        r.setAllowContentAccess(false);
        r.setUserAgentString(r.getUserAgentString() + " MedTwinAndroid/1.2");
        CookieManager.getInstance().setAcceptThirdPartyCookies(web, false);
        web.setDownloadListener((url, agent, disposition, type, taille) -> telecharger(url, disposition, type));
        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest demande) {
                Uri lien = demande.getUrl();
                if ("tel".equals(lien.getScheme())) {
                    composer(lien);
                    return true;
                }
                // Tout ce qui n'est pas notre serveur est refusé.
                return !memeServeur(lien);
            }

            @Override
            public void onReceivedError(WebView v, WebResourceRequest demande, WebResourceError erreur) {
                if (demande.isForMainFrame()) {
                    echec = true;
                    afficher(false);
                    // Le réseau ou le serveur reviennent souvent en quelques secondes : on réessaie seul.
                    web.removeCallbacks(reessayer);
                    web.postDelayed(reessayer, 3000);
                }
            }

            @Override
            public void onPageCommitVisible(WebView v, String url) {
                if (!echec) {
                    web.removeCallbacks(reessayer); // la page est là : plus besoin de réessayer
                }
            }

            @Override
            public void onPageFinished(WebView v, String url) {
                if (!echec) {
                    afficher(true);
                    CookieManager.getInstance().flush(); // la session survit à la fermeture de l'app
                }
            }
        });
    }

    /** Enregistre le rapport du patient dans les téléchargements du téléphone. */
    private void telecharger(String url, String disposition, String type) {
        String session = CookieManager.getInstance().getCookie(url);
        if (!memeServeur(Uri.parse(url)) || session == null) {
            return;
        }
        String nom = URLUtil.guessFileName(url, disposition, type);
        DownloadManager.Request demande = new DownloadManager.Request(Uri.parse(url));
        demande.addRequestHeader("Cookie", session);
        demande.setMimeType(type);
        demande.setTitle(nom);
        demande.setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED);
        if (Build.VERSION.SDK_INT >= 29) {
            demande.setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, nom);
        } else { // avant Android 10, le dossier commun demanderait une autorisation de plus
            demande.setDestinationInExternalFilesDir(this, Environment.DIRECTORY_DOWNLOADS, nom);
        }
        rapport = ((DownloadManager) getSystemService(DOWNLOAD_SERVICE)).enqueue(demande);
        Toast.makeText(this, R.string.rapport_en_cours, Toast.LENGTH_SHORT).show();
    }

    /** Écran affiché quand le serveur ne répond pas : réessayer ou changer l'adresse. */
    private void creerPanne() {
        panne = new LinearLayout(this);
        panne.setOrientation(LinearLayout.VERTICAL);
        panne.setGravity(Gravity.CENTER);
        panne.setPadding(dp(28), dp(28), dp(28), dp(28));
        panne.setVisibility(View.GONE);
        panne.addView(texte(R.string.panne_titre, 24));
        panne.addView(texte(R.string.panne_texte, 17));
        panne.addView(bouton(R.string.reessayer, v -> charger()));
        panne.addView(bouton(R.string.adresse, v -> demanderAdresse()));
    }

    /** Un texte de l'écran de panne. */
    private TextView texte(int id, int taille) {
        TextView t = new TextView(this);
        t.setText(id);
        t.setTextSize(taille);
        t.setTextColor(Color.WHITE);
        t.setGravity(Gravity.CENTER);
        t.setPadding(0, 0, 0, dp(18));
        return t;
    }

    /** Un bouton de l'écran de panne. */
    private Button bouton(int id, View.OnClickListener action) {
        Button b = new Button(this);
        b.setText(id);
        b.setAllCaps(false);
        b.setTextSize(17);
        b.setOnClickListener(action);
        return b;
    }

    /** Réglages gardés sur le téléphone : seulement l'adresse du serveur. */
    private static SharedPreferences reglages(Context c) {
        return c.getSharedPreferences("medtwin", MODE_PRIVATE);
    }

    /** Adresse du serveur. Par défaut, l'ordinateur vu depuis l'émulateur. */
    static String serveur(Context c) {
        return reglages(c).getString("serveur", c.getString(R.string.serveur));
    }

    /** Vrai si ce lien mène bien à notre serveur. */
    private boolean memeServeur(Uri lien) {
        Uri s = Uri.parse(serveur(this));
        return s.getScheme() != null && s.getScheme().equals(lien.getScheme())
                && s.getHost() != null && s.getHost().equals(lien.getHost()) && s.getPort() == lien.getPort();
    }

    /** Recharge, et recommence tant que la page n'est pas là : une connexion peut rester sans réponse. */
    private void relancer() {
        charger();
        web.postDelayed(reessayer, 8000);
    }

    /** Charge, ou recharge, la page. */
    private void charger() {
        echec = false;
        web.loadUrl(serveur(this));
    }

    /** Montre la page ou l'écran de panne, jamais les deux. */
    private void afficher(boolean page) {
        web.setVisibility(page ? View.VISIBLE : View.GONE);
        panne.setVisibility(page ? View.GONE : View.VISIBLE);
    }

    /** Ouvre le clavier d'appel avec le numéro : c'est toujours la personne qui lance l'appel. */
    private void composer(Uri numero) {
        try {
            startActivity(new Intent(Intent.ACTION_DIAL, numero));
        } catch (ActivityNotFoundException e) {
            Toast.makeText(this, R.string.pas_de_telephone, Toast.LENGTH_LONG).show();
        }
    }

    /** Permet de changer l'adresse du serveur, pour un vrai téléphone. */
    private void demanderAdresse() {
        EditText champ = new EditText(this);
        champ.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        champ.setText(serveur(this));
        new AlertDialog.Builder(this)
                .setTitle(R.string.adresse)
                .setView(champ)
                .setNegativeButton(R.string.annuler, null)
                .setPositiveButton(R.string.enregistrer, (d, i) -> {
                    String a = champ.getText().toString().trim().replaceAll("/+$", "");
                    Uri u = Uri.parse(a);
                    if (("http".equals(u.getScheme()) || "https".equals(u.getScheme())) && u.getHost() != null) {
                        reglages(this).edit().putString("serveur", a).apply();
                        charger();
                    } else {
                        Toast.makeText(this, R.string.adresse_invalide, Toast.LENGTH_LONG).show();
                    }
                })
                .show();
    }

    /** Taille identique sur tous les écrans. */
    private int dp(int v) {
        return Math.round(v * getResources().getDisplayMetrics().density);
    }

    @Override
    protected void onDestroy() {
        unregisterReceiver(rapportPret);
        web.removeCallbacks(reessayer);
        web.destroy();
        super.onDestroy();
    }
}
