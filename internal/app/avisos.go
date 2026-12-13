package app

import (
	"context"
	"errors"
	"flag"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"time"

	"github.com/mugar123/cines/internal/avisos"
	"github.com/mugar123/cines/internal/perfil"
	"github.com/mugar123/cines/internal/planes"
)

const usageAlerts = "cines avisos activar --hora HH:MM [--silencio 22:00-08:00] [--estrenos] | estado | pausar | borrar-historial"

var errSilence = errors.New("intervalo de silencio")

// Check again after network requests and after waiting for the history lock.
// A suppressed notification must stay eligible for the next run.
func notifyOutsideQuiet(s avisos.Schedule, now func() time.Time, send func(int) error) func([]planes.Session) error {
	return func(items []planes.Session) error {
		quiet, err := s.IsQuiet(now())
		if err != nil {
			return err
		}
		if quiet {
			return errSilence
		}
		return send(len(items))
	}
}

func (a App) alertCommand(ctx context.Context, w io.Writer, args []string) error {
	if len(args) == 0 || args[0] == "--help" {
		fmt.Fprintln(w, usageAlerts)
		return nil
	}
	cmd := args[0]
	if len(args) == 1 && cmd == "borrar-historial" {
		if err := a.Store.ResetAlerts(); err != nil {
			return err
		}
		fmt.Fprintln(w, "Historial de avisos borrado. Las coincidencias actuales volverán a aparecer.")
		return nil
	}
	if len(args) == 1 && (cmd == "estado" || cmd == "pausar") {
		m, err := avisos.Local()
		if err != nil {
			return err
		}
		if cmd == "pausar" {
			if err = m.Pause(ctx); err != nil {
				return err
			}
			fmt.Fprintln(w, "Avisos diarios desactivados. Se conserva el historial.")
			return nil
		}
		status, err := m.Status(ctx)
		if err == nil {
			fmt.Fprintln(w, status)
		}
		return err
	}
	if cmd != "activar" && cmd != "ejecutar" && cmd != "previsualizar" {
		return errors.New(usageAlerts)
	}
	var s avisos.Schedule
	fs := flag.NewFlagSet("avisos", flag.ContinueOnError)
	fs.SetOutput(io.Discard)
	fs.StringVar(&s.At, "hora", "", "hora diaria del Mac, HH:MM")
	fs.StringVar(&s.Quiet, "silencio", "22:00-08:00", "intervalo sin avisos")
	fs.BoolVar(&s.Releases, "estrenos", false, "solo títulos marcados como estreno")
	if err := fs.Parse(args[1:]); err != nil {
		if errors.Is(err, flag.ErrHelp) {
			fs.SetOutput(w)
			fs.Usage()
			return nil
		}
		return usageErrorf("%v", err)
	}
	if fs.NArg() != 0 {
		return errors.New(usageAlerts)
	}
	if err := s.Validate(); err != nil {
		return err
	}
	if cmd == "ejecutar" {
		// launchd may defer a job until wake-up, including during quiet hours.
		if quiet, _ := s.IsQuiet(time.Now()); quiet {
			return nil
		}
		a.notify = notifyOutsideQuiet(s, time.Now, func(count int) error { return avisos.Notify(ctx, count) })
		_, err := a.search(ctx, planes.Query{Watch: true, Releases: s.Releases, Limit: 100}, true)
		if errors.Is(err, errSilence) {
			return nil
		}
		return err
	}
	exe, err := os.Executable()
	if err != nil {
		return err
	}
	dir, err := filepath.Abs(a.Store.Dir)
	if err != nil {
		return err
	}
	body, err := s.Plist(exe, dir)
	if err != nil {
		return err
	}
	if cmd == "previsualizar" {
		_, err = w.Write(body)
		return err
	}
	cfg, err := a.Store.Config()
	if err != nil {
		return err
	}
	if err = cfg.Place.Validate(); err != nil {
		return fmt.Errorf("guarda una ubicación con cines config set ciudad o coords")
	}
	if _, err = perfil.Load(cfg.Export, cfg.Aliases); err != nil {
		return err
	}
	m, err := avisos.Local()
	if err != nil {
		return err
	}
	if err = m.Install(ctx, body); err != nil {
		return err
	}
	fmt.Fprintf(w, "Avisos diarios activados a las %s, hora local del Mac. Pausa con cines avisos pausar.\n", s.At)
	return nil
}
