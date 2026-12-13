// Package avisos implements opt-in daily screenings checks on macOS.
// It does not expose a scheduler or write access through MCP.
package avisos

import (
	"bytes"
	"context"
	"encoding/xml"
	"errors"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strings"
	"time"
)

const label = "com.github.mugar123.cines.avisos"
const marker = "<!-- CINES daily reminder v1 -->"

type Schedule struct {
	At       string
	Quiet    string
	Releases bool
}

func parseClock(s string) (int, error) {
	t, err := time.Parse("15:04", s)
	if err != nil || t.Format("15:04") != s {
		return 0, fmt.Errorf("usa una hora HH:MM de 00:00 a 23:59")
	}
	return t.Hour()*60 + t.Minute(), nil
}

func (s Schedule) IsQuiet(now time.Time) (bool, error) {
	a, b, ok := strings.Cut(s.Quiet, "-")
	start, e1 := parseClock(a)
	end, e2 := parseClock(b)
	if !ok || e1 != nil || e2 != nil || start == end {
		return false, fmt.Errorf("indica el silencio como HH:MM-HH:MM, con horas distintas")
	}
	m := now.Hour()*60 + now.Minute()
	if start < end {
		return m >= start && m < end, nil
	}
	return m >= start || m < end, nil
}

func (s Schedule) Validate() error {
	m, err := parseClock(s.At)
	if err != nil {
		return err
	}
	quiet, err := s.IsQuiet(time.Date(2000, 1, 1, m/60, m%60, 0, 0, time.UTC))
	if err != nil {
		return err
	}
	if quiet {
		return fmt.Errorf("elige una hora fuera del intervalo de silencio")
	}
	return nil
}

// Plist uses a fixed command. Only the local profile path is included in
// the environment, never OAuth tokens, locations or personal watchlists.
func (s Schedule) Plist(exe, profile string) ([]byte, error) {
	if err := s.Validate(); err != nil {
		return nil, err
	}
	if !filepath.IsAbs(exe) || !filepath.IsAbs(profile) {
		return nil, fmt.Errorf("se necesitan rutas absolutas")
	}
	m, _ := parseClock(s.At)
	var b bytes.Buffer
	b.WriteString(xml.Header + marker + "\n<plist version=\"1.0\"><dict>\n")
	b.WriteString("<key>Label</key><string>" + label + "</string>\n<key>ProgramArguments</key><array>\n")
	args := []string{exe, "avisos", "ejecutar", "--hora", s.At, "--silencio", s.Quiet}
	if s.Releases {
		args = append(args, "--estrenos")
	}
	for _, arg := range args {
		b.WriteString("<string>")
		_ = xml.EscapeText(&b, []byte(arg))
		b.WriteString("</string>\n")
	}
	b.WriteString("</array>\n<key>EnvironmentVariables</key><dict><key>CINES_HOME</key><string>")
	_ = xml.EscapeText(&b, []byte(profile))
	b.WriteString("</string></dict>\n")
	fmt.Fprintf(&b, "<key>StartCalendarInterval</key><dict><key>Hour</key><integer>%d</integer><key>Minute</key><integer>%d</integer></dict>\n", m/60, m%60)
	b.WriteString("</dict></plist>\n")
	return b.Bytes(), nil
}

type Manager struct {
	path, domain string
	run          func(context.Context, ...string) error
}

func Local() (Manager, error) {
	if runtime.GOOS != "darwin" {
		return Manager{}, fmt.Errorf("la programación local requiere macOS. Usa cines alertas para consultar una vez")
	}
	home, err := os.UserHomeDir()
	if err != nil {
		return Manager{}, err
	}
	return Manager{path: filepath.Join(home, "Library", "LaunchAgents", label+".plist"), domain: fmt.Sprintf("gui/%d", os.Getuid()),
		run: func(ctx context.Context, args ...string) error {
			return exec.CommandContext(ctx, "/bin/launchctl", args...).Run()
		}}, nil
}

func (m Manager) Status(ctx context.Context) (string, error) {
	body, err := os.ReadFile(m.path)
	if errors.Is(err, os.ErrNotExist) {
		return "Avisos desactivados.", nil
	}
	if err != nil {
		return "", err
	}
	if !bytes.HasPrefix(body, []byte(xml.Header+marker)) {
		return "", fmt.Errorf("archivo de programación ajeno a CINES")
	}
	if err = m.run(ctx, "print", m.domain+"/"+label); err != nil {
		return "Programación guardada, sin confirmar que esté cargada.", nil
	}
	var data struct {
		Args []string `xml:"dict>array>string"`
	}
	if err = xml.Unmarshal(body, &data); err != nil || len(data.Args) < 7 {
		return "", fmt.Errorf("programación ilegible")
	}
	return fmt.Sprintf("Avisos diarios a las %s, con silencio de %s.", data.Args[4], data.Args[6]), nil
}

func (m Manager) Install(ctx context.Context, body []byte) error {
	if err := os.MkdirAll(filepath.Dir(m.path), 0700); err != nil {
		return err
	}
	f, err := os.OpenFile(m.path, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0600)
	if errors.Is(err, os.ErrExist) {
		return fmt.Errorf("ya hay una programación. Ejecuta cines avisos pausar antes de cambiarla")
	}
	if err != nil {
		return err
	}
	_, writeErr := f.Write(body)
	closeErr := f.Close()
	if err = errors.Join(writeErr, closeErr); err == nil {
		err = m.run(ctx, "bootstrap", m.domain, m.path)
	}
	if err != nil {
		return errors.Join(fmt.Errorf("no se pudo activar la programación: %w", err), os.Remove(m.path))
	}
	return nil
}

func (m Manager) Pause(ctx context.Context) error {
	st, err := os.Lstat(m.path)
	if errors.Is(err, os.ErrNotExist) {
		return nil
	}
	if err != nil {
		return err
	}
	if !st.Mode().IsRegular() {
		return fmt.Errorf("se esperaba un archivo de programación normal")
	}
	body, err := os.ReadFile(m.path)
	if err != nil {
		return err
	}
	if !bytes.HasPrefix(body, []byte(xml.Header+marker)) {
		return fmt.Errorf("el archivo de programación no pertenece a CINES")
	}
	target := m.domain + "/" + label
	if err = m.run(ctx, "bootout", target); err != nil {
		var exit *exec.ExitError
		if !errors.As(err, &exit) || exit.ExitCode() != 3 {
			return fmt.Errorf("no se pudo pausar la programación: %w", err)
		}
	}
	return os.Remove(m.path)
}

// The script is static. Do not interpolate a provider's titles in executable
// code or expose them on the lock screen.
func Notify(ctx context.Context, count int) error {
	if runtime.GOOS != "darwin" {
		return fmt.Errorf("las notificaciones locales requieren macOS")
	}
	text := fmt.Sprintf("%d películas nuevas de tus pendientes tienen sesiones cerca. Consulta cines pendientes.", count)
	if count == 1 {
		text = "Una película de tus pendientes tiene sesiones cerca. Consulta cines pendientes."
	}
	const script = "on run argv\n display notification (item 1 of argv) with title \"CINES\"\nend run"
	notifyCtx, cancel := context.WithTimeout(ctx, 10*time.Second)
	defer cancel()
	return exec.CommandContext(notifyCtx, "/usr/bin/osascript", "-e", script, "--", text).Run()
}
