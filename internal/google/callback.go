package google

import (
	"context"
	"crypto/subtle"
	"errors"
	"io"
	"log"
	"net"
	"net/http"
	"time"

	"golang.org/x/oauth2"
)

func authorize(ctx context.Context, cfg *oauth2.Config, verifier string, open func(string) bool) (string, error) {
	ctx, cancel := context.WithTimeout(ctx, 3*time.Minute)
	defer cancel()
	listener, err := new(net.ListenConfig).Listen(ctx, "tcp4", "127.0.0.1:0")
	if err != nil {
		return "", errors.New("no se pudo abrir el puerto local de autorización")
	}
	host := listener.Addr().String()
	cfg.RedirectURL = "http://" + host + "/"
	state := oauth2.GenerateVerifier()
	result := make(chan string, 1)
	server := &http.Server{
		ReadTimeout: 5 * time.Second, WriteTimeout: 5 * time.Second, MaxHeaderBytes: 8192,
		ErrorLog: log.New(io.Discard, "", 0),
		Handler: http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			w.Header().Set("Cache-Control", "no-store")
			w.Header().Set("Referrer-Policy", "no-referrer")
			w.Header().Set("Content-Security-Policy", "default-src 'none'")
			q := r.URL.Query()
			if r.Host != host || r.Method != http.MethodGet || r.URL.Path != "/" || len(q["state"]) != 1 || subtle.ConstantTimeCompare([]byte(q.Get("state")), []byte(state)) != 1 {
				http.Error(w, "Solicitud no válida", http.StatusBadRequest)
				return
			}
			code := ""
			if len(q["code"]) == 1 && !q.Has("error") {
				code = q.Get("code")
			}
			select {
			case result <- code:
				io.WriteString(w, "CINES ha recibido la respuesta. Cierra esta pestaña y vuelve a la terminal.")
			default:
				http.Error(w, "Solicitud ya atendida", http.StatusConflict)
			}
		}),
	}
	failed := make(chan struct{})
	go func() { _ = server.Serve(listener); close(failed) }()
	defer func() {
		shutdown, stop := context.WithTimeout(context.Background(), time.Second)
		defer stop()
		if server.Shutdown(shutdown) != nil {
			_ = server.Close()
		}
	}()
	address := cfg.AuthCodeURL(state, oauth2.AccessTypeOffline, oauth2.ApprovalForce, oauth2.S256ChallengeOption(verifier))
	if !open(address) {
		return "", errors.New("no se pudo abrir el navegador de macOS")
	}
	select {
	case code := <-result:
		if code == "" {
			return "", errors.New("no se autorizó el acceso a Google Calendar")
		}
		return code, nil
	case <-ctx.Done():
		return "", errors.New("autorización cancelada o caducada")
	case <-failed:
		return "", errors.New("se interrumpió el servicio local de autorización")
	}
}
