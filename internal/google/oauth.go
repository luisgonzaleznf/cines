package google

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"os"
	"strings"
	"sync"

	"golang.org/x/oauth2"
)

const (
	availabilityScope = "https://www.googleapis.com/auth/calendar.freebusy"
	revokeURL         = "https://oauth2.googleapis.com/revoke"
)

// Serialize refreshes from concurrent MCP requests and local disconnects.
var calendarMu sync.Mutex

type calendarStore interface {
	read() ([]byte, error) // nil, nil if absent
	write(data []byte, create bool) error
	remove() error
}

type credentials struct {
	ID     string `json:"client_id"`
	Secret string `json:"client_secret"`
}

type account struct {
	Client credentials
	Token  oauth2.Token
}

func (c credentials) config() *oauth2.Config {
	// Never use server URLs supplied by a credentials file.
	return &oauth2.Config{
		ClientID: c.ID, ClientSecret: c.Secret, Scopes: []string{availabilityScope},
		Endpoint: oauth2.Endpoint{
			AuthURL:   "https://accounts.google.com/o/oauth2/v2/auth",
			TokenURL:  "https://oauth2.googleapis.com/token",
			AuthStyle: oauth2.AuthStyleInParams,
		},
	}
}

func readCredentials(path string) (credentials, error) {
	var file struct{ Installed credentials }
	f, err := os.Open(path)
	if err != nil {
		return credentials{}, errors.New("no se pudo abrir el JSON de OAuth de escritorio")
	}
	defer f.Close()
	data, err := io.ReadAll(io.LimitReader(f, 65537))
	if err != nil || len(data) > 65536 || json.Unmarshal(data, &file) != nil || file.Installed.ID == "" || file.Installed.Secret == "" {
		return credentials{}, errors.New("se necesita el JSON de un cliente OAuth de Google de tipo aplicación de escritorio")
	}
	return file.Installed, nil
}

func loadAccount(store calendarStore) (*account, error) {
	if store == nil {
		return nil, nil
	}
	data, err := store.read()
	if err != nil || data == nil {
		return nil, err
	}
	var a account
	if json.Unmarshal(data, &a) != nil || a.Client.ID == "" || a.Client.Secret == "" || a.Token.RefreshToken == "" {
		return nil, errors.New("credencial de calendario dañada. Desconecta y vuelve a conectar")
	}
	return &a, nil
}

func (a *account) save(store calendarStore, create bool) error {
	t := &a.Token
	if !t.Valid() || t.Expiry.IsZero() || t.RefreshToken == "" || !strings.EqualFold(t.Type(), "Bearer") {
		return errors.New("Google no entregó una credencial renovable válida. Repite la autorización")
	}
	if scope := t.Extra("scope"); scope != nil && scope != availabilityScope {
		return errors.New("Google no confirmó el permiso exclusivo de disponibilidad")
	}
	data, err := json.Marshal(a)
	if err != nil || len(data) > 65536 {
		return errors.New("credencial de calendario no válida")
	}
	return store.write(data, create)
}

// CalendarStatus checks local storage only. An environment token is independent.
func CalendarStatus() (bool, error) {
	a, err := loadAccount(systemStore())
	return a != nil, err
}

func oauthContext(ctx context.Context, tr http.RoundTripper) context.Context {
	return context.WithValue(ctx, oauth2.HTTPClient, httpClient(tr))
}

// ConnectCalendar performs interactive authorization only from the CLI.
func ConnectCalendar(ctx context.Context, credentialsPath string, out io.Writer) error {
	return connect(ctx, credentialsPath, out, systemStore(), openBrowser, nil)
}

func connect(ctx context.Context, path string, out io.Writer, store calendarStore, open func(string) bool, tr http.RoundTripper) error {
	if store == nil {
		return errors.New("el llavero requiere macOS con CGO. Usa CINES_GOOGLE_TOKEN o --ocupado")
	}
	client, err := readCredentials(path)
	if err != nil {
		return err
	}
	if existing, err := loadAccount(store); err != nil {
		return err
	} else if existing != nil {
		return errors.New("ya hay un calendario vinculado. Ejecuta cines calendario desconectar antes de cambiarlo")
	}
	cfg := client.config()
	verifier := oauth2.GenerateVerifier()
	fmt.Fprintln(out, "Autoriza la consulta de disponibilidad en el navegador y vuelve aquí. La espera caduca en 3 minutos.")
	code, err := authorize(ctx, cfg, verifier, open)
	if err != nil {
		return err
	}
	token, err := cfg.Exchange(oauthContext(ctx, tr), code, oauth2.VerifierOption(verifier))
	// OAuth errors can contain the response body. Never print or wrap them.
	if err != nil {
		return errors.New("Google no completó la autorización. Comprueba el cliente de escritorio y vuelve a intentarlo")
	}
	a := account{Client: client, Token: *token}
	if err := a.save(store, true); err != nil {
		return fmt.Errorf("%w. Revisa los permisos concedidos en https://myaccount.google.com/connections", err)
	}
	return nil
}

func accessToken(ctx context.Context, store calendarStore, tr http.RoundTripper) (string, error) {
	calendarMu.Lock()
	defer calendarMu.Unlock()
	a, err := loadAccount(store)
	if err != nil {
		return "", err
	}
	if a == nil {
		return "", errors.New("conecta Google con cines calendario conectar RUTA_JSON, define CINES_GOOGLE_TOKEN o usa --ocupado")
	}
	if a.Token.Valid() && !a.Token.Expiry.IsZero() {
		return a.Token.AccessToken, nil
	}
	token, err := a.Client.config().TokenSource(oauthContext(ctx, tr), &oauth2.Token{RefreshToken: a.Token.RefreshToken}).Token()
	if err != nil {
		var failure *oauth2.RetrieveError
		if errors.As(err, &failure) && failure.ErrorCode == "invalid_grant" {
			return "", errors.New("Google rechazó la renovación. Desconecta y vuelve a conectar el calendario")
		}
		return "", errors.New("no se pudo renovar el acceso a Google Calendar. Vuelve a intentarlo")
	}
	a.Token = *token
	if err := a.save(store, false); err != nil {
		return "", err
	}
	return token.AccessToken, nil
}

// DisconnectCalendar removes local access even when Google is unreachable.
func DisconnectCalendar(ctx context.Context) error {
	return disconnect(ctx, systemStore(), nil)
}

func disconnect(ctx context.Context, store calendarStore, tr http.RoundTripper) error {
	calendarMu.Lock()
	defer calendarMu.Unlock()
	if store == nil {
		return nil
	}
	data, err := store.read()
	if err != nil || data == nil {
		return err
	}
	if err := store.remove(); err != nil {
		return err
	}
	var a account
	if json.Unmarshal(data, &a) == nil && a.Token.RefreshToken != "" {
		form := url.Values{"token": {a.Token.RefreshToken}}
		req, err := http.NewRequestWithContext(ctx, http.MethodPost, revokeURL, strings.NewReader(form.Encode()))
		if err == nil {
			req.Header.Set("Content-Type", "application/x-www-form-urlencoded")
			resp, err := httpClient(tr).Do(req)
			if err == nil {
				resp.Body.Close()
				if resp.StatusCode == http.StatusOK {
					return nil
				}
			}
		}
	}
	return errors.New("credencial local borrada. No se pudo confirmar la revocación en Google. Revisa https://myaccount.google.com/connections")
}
