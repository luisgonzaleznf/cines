package google

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"io"
	"net"
	"net/http"
	"net/url"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"golang.org/x/oauth2"
)

type memoryStore struct{ data []byte }

func (s *memoryStore) read() ([]byte, error) { return s.data, nil }
func (s *memoryStore) write(data []byte, create bool) error {
	if create != (s.data == nil) {
		return errors.New("operación incorrecta")
	}
	s.data = data
	return nil
}
func (s *memoryStore) remove() error { s.data = nil; return nil }

func fakeJSON(t *testing.T, data string) string {
	t.Helper()
	path := filepath.Join(t.TempDir(), "client.json")
	if err := os.WriteFile(path, []byte(data), 0600); err != nil {
		t.Fatal(err)
	}
	return path
}

// Restricted runners may deny even loopback sockets. Do not mask other failures.
func requireLoopback(t *testing.T) {
	t.Helper()
	l, err := net.Listen("tcp4", "127.0.0.1:0")
	if errors.Is(err, os.ErrPermission) {
		t.Skip("el entorno impide abrir puertos locales")
	}
	if err != nil {
		t.Fatal(err)
	}
	l.Close()
}

func TestCalendarDesktopFlow(t *testing.T) {
	requireLoopback(t)
	path := fakeJSON(t, `{"installed":{"client_id":"test","client_secret":"fake-secret","auth_uri":"https://untrusted.invalid","token_uri":"https://untrusted.invalid"}}`)
	var store memoryStore
	var out bytes.Buffer
	var auth url.Values
	browser := func(address string) bool {
		u, err := url.Parse(address)
		if err != nil || u.Scheme != "https" || u.Host != "accounts.google.com" || strings.Contains(address, "fake-secret") {
			t.Fatal("URL de autorización no válida")
		}
		auth = u.Query()
		if auth.Get("scope") != availabilityScope || auth.Get("access_type") != "offline" || auth.Get("code_challenge_method") != "S256" || len(auth.Get("state")) < 40 {
			t.Fatal("permiso, PKCE o state incorrectos")
		}
		redirect, err := url.Parse(auth.Get("redirect_uri"))
		if err != nil || redirect.Hostname() != "127.0.0.1" || redirect.Port() == "" {
			t.Fatal("redirige fuera del equipo")
		}
		for _, check := range []struct {
			query  string
			status int
		}{
			{"state=otro&code=mal", 400},
			{"state=" + auth.Get("state") + "&state=otro&code=mal", 400},
			{"state=" + auth.Get("state") + "&code=test-code", 200},
		} {
			resp, err := httpClient(nil).Get(redirect.String() + "?" + check.query)
			if err != nil {
				t.Fatal(err)
			}
			resp.Body.Close()
			if resp.StatusCode != check.status || resp.Header.Get("Cache-Control") != "no-store" {
				t.Fatal("callback no validado")
			}
		}
		return true
	}
	calls := 0
	tr := roundtrip(func(r *http.Request) (*http.Response, error) {
		calls++
		if r.Method != "POST" || r.URL.RawQuery != "" || r.ParseForm() != nil {
			t.Fatal("credencial fuera del cuerpo")
		}
		form := r.PostForm
		if calls == 3 {
			if r.URL.String() != revokeURL || form.Get("token") != "fake-refresh" || store.data != nil {
				t.Fatal("revocación incorrecta")
			}
			return response("{}")
		}
		if r.URL.String() != "https://oauth2.googleapis.com/token" || form.Get("client_secret") != "fake-secret" {
			t.Fatal("destino o credencial incorrectos")
		}
		if calls == 1 {
			verifier := form.Get("code_verifier")
			if verifier == "" || verifier == auth.Get("state") || oauth2.S256ChallengeFromVerifier(verifier) != auth.Get("code_challenge") || form.Get("redirect_uri") != auth.Get("redirect_uri") || form.Get("code") != "test-code" {
				t.Fatal("intercambio sin PKCE o código incorrecto")
			}
			return response(`{"access_token":"fake-access","refresh_token":"fake-refresh","expires_in":3600,"scope":"https://www.googleapis.com/auth/calendar.freebusy"}`)
		}
		if form.Get("grant_type") != "refresh_token" || form.Get("refresh_token") != "fake-refresh" {
			t.Fatal("renovación incorrecta")
		}
		return response(`{"access_token":"fake-new","expires_in":3600}`)
	})
	ctx := t.Context()
	if err := connect(ctx, path, &out, &store, browser, tr); err != nil {
		t.Fatal(err)
	}
	if strings.Contains(out.String(), "fake-") || strings.Contains(out.String(), "test-code") || strings.Contains(out.String(), auth.Get("state")) {
		t.Fatal("salida sensible")
	}
	if token, err := accessToken(ctx, &store, tr); err != nil || token != "fake-access" || calls != 1 {
		t.Fatal("no reutiliza el token")
	}
	a, err := loadAccount(&store)
	if err != nil {
		t.Fatal(err)
	}
	a.Token.Expiry = time.Now().Add(-time.Hour)
	store.data, _ = json.Marshal(a)
	if token, err := accessToken(ctx, &store, tr); err != nil || token != "fake-new" || calls != 2 {
		t.Fatal("renovación fallida")
	}
	if err := disconnect(ctx, &store, tr); err != nil {
		t.Fatal(err)
	}
	if err := disconnect(ctx, &store, tr); err != nil || calls != 3 || store.data != nil {
		t.Fatal("desconexión no idempotente")
	}
}

func TestCalendarNoSecretsOnFailure(t *testing.T) {
	store := &memoryStore{data: []byte(`{"Client":{"client_id":"test","client_secret":"privado"},"Token":{"refresh_token":"privado"}}`)}
	tr := roundtrip(func(*http.Request) (*http.Response, error) {
		resp, _ := response(`{"error":"invalid_grant","error_description":"privado"}`)
		resp.StatusCode = 400
		return resp, nil
	})
	if token, err := accessToken(t.Context(), store, tr); err == nil || token != "" || strings.Contains(err.Error(), "privado") {
		t.Fatal("falló la protección del error OAuth")
	}
	if err := disconnect(t.Context(), store, tr); err == nil || strings.Contains(err.Error(), "privado") || store.data != nil {
		t.Fatal("no borró la credencial local")
	}
	path := fakeJSON(t, `{"web":{"client_id":"test","client_secret":"privado"}}`)
	if err := connect(t.Context(), path, io.Discard, store, nil, tr); err == nil || strings.Contains(err.Error(), "privado") {
		t.Fatal("acepta credenciales web")
	}
	for _, extra := range []string{`"scope":"otro","refresh_token":"fake"`, `"scope":"https://www.googleapis.com/auth/calendar.freebusy"`} {
		src := roundtrip(func(*http.Request) (*http.Response, error) {
			return response(`{"access_token":"fake","expires_in":3600,` + extra + `}`)
		})
		token, err := (credentials{}).config().Exchange(oauthContext(t.Context(), src), "fake-code")
		if err != nil {
			t.Fatal(err)
		}
		if (&account{Token: *token}).save(store, true) == nil || store.data != nil {
			t.Fatal("acepta credencial con permisos excesivos o sin renovación")
		}
	}
}

func TestCalendarCallbackCancelled(t *testing.T) {
	requireLoopback(t)
	ctx, cancel := context.WithCancel(t.Context())
	defer cancel()
	_, err := authorize(ctx, (&credentials{}).config(), "test", func(string) bool { cancel(); return true })
	if err == nil || !strings.Contains(err.Error(), "cancelada") {
		t.Fatal(err)
	}
}

func TestCalendarRefreshRotationAndRevocation(t *testing.T) {
	store := &memoryStore{data: []byte(`{"Client":{"client_id":"test","client_secret":"fake"},"Token":{"refresh_token":"old"}}`)}
	calls := 0
	tr := roundtrip(func(r *http.Request) (*http.Response, error) {
		calls++
		if r.Method != "POST" || r.URL.RawQuery != "" || r.ParseForm() != nil {
			t.Fatal("formulario inválido")
		}
		if calls == 1 {
			if r.PostForm.Get("refresh_token") != "old" {
				t.Fatal("no utilizó la credencial original")
			}
			return response(`{"access_token":"current","refresh_token":"rotated","expires_in":3600}`)
		}
		if r.URL.String() != revokeURL || r.PostForm.Get("token") != "rotated" {
			t.Fatal("no revocó la credencial renovada")
		}
		return response("{}")
	})
	for range 2 {
		if token, err := accessToken(t.Context(), store, tr); err != nil || token != "current" || calls != 1 {
			t.Fatal("no reutiliza la credencial renovada")
		}
	}
	if err := disconnect(t.Context(), store, tr); err != nil || calls != 2 || store.data != nil {
		t.Fatal("falló la desconexión")
	}
}
