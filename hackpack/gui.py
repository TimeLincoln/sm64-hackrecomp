"""Packager GUI for hackers: `python -m hackpack gui`. Fills in and runs `hackpack create`."""
import pathlib, subprocess, sys, threading, tomllib
import tkinter as tk
from tkinter import ttk, filedialog

from . import recomp, emuscan, saveid

ROOT = pathlib.Path(__file__).resolve().parent.parent


def release_profiles():
    """[(id, label)] for supported HackerSM64 releases, newest first."""
    out = []
    for p in (ROOT / 'profiles').glob('hackersm64-*.toml'):
        prof = tomllib.load(open(p, 'rb'))
        if prof.get('unsupported'): continue
        out.append((prof['id'], 'HackerSM64 ' + prof['id'].removeprefix('hackersm64-'), prof.get('emutest_family', '2.1')))
    return sorted(out, key=lambda x: [int(n) for n in x[0].removeprefix('hackersm64-').split('.')], reverse=True)


class App(ttk.Frame):
    def __init__(self, master):
        super().__init__(master, padding=12)
        self.grid(sticky='nsew'); master.columnconfigure(0, weight=1); master.rowconfigure(0, weight=1)
        self.columnconfigure(1, weight=1)
        self.releases = release_profiles()
        self.emulators = [(k, v['label']) for k, v in recomp.EMULATORS.items() if k != 'console']
        self.v = {k: tk.StringVar() for k in ('release', 'vanilla', 'hack', 'elf', 'build_dir', 'hack_source', 'name',
                                               'output', 'target', 'emulator', 'save_id', 'save_format')}
        self.v['release'].set(self.releases[0][1]); self.v['target'].set('Console')
        self.v['emulator'].set(self.emulators[0][1])
        r = 0

        def row(label, widget, button=None):
            nonlocal r
            ttk.Label(self, text=label).grid(row=r, column=0, sticky='w', padx=(0, 8), pady=3)
            widget.grid(row=r, column=1, sticky='ew', pady=3)
            if button: button.grid(row=r, column=2, padx=(6, 0), pady=3)
            r += 1

        def pick(var, kind, **kw):
            def f():
                p = {'open': filedialog.askopenfilename, 'save': filedialog.asksaveasfilename,
                     'dir': filedialog.askdirectory}[kind](**kw)
                if p: var.set(p)
            return f

        roms = [('N64 ROM', '*.z64'), ('All files', '*')]
        row('HackerSM64 version', ttk.Combobox(self, textvariable=self.v['release'], state='readonly',
                                               values=[r[1] for r in self.releases]))
        row('Vanilla SM64 (US) ROM', ttk.Entry(self, textvariable=self.v['vanilla']),
            ttk.Button(self, text='Browse…', command=pick(self.v['vanilla'], 'open', filetypes=roms)))
        row('Your hack ROM', ttk.Entry(self, textvariable=self.v['hack']),
            ttk.Button(self, text='Browse…', command=pick(self.v['hack'], 'open', filetypes=roms)))
        row('Your hack ELF', ttk.Entry(self, textvariable=self.v['elf']),
            ttk.Button(self, text='Browse…', command=pick(self.v['elf'], 'open', filetypes=[('ELF', '*.elf'), ('All files', '*')])))
        row('Build folder (build/us_n64)', ttk.Entry(self, textvariable=self.v['build_dir']),
            ttk.Button(self, text='Browse…', command=pick(self.v['build_dir'], 'dir')))
        row('Hack source folder', ttk.Entry(self, textvariable=self.v['hack_source']),
            ttk.Button(self, text='Browse…', command=pick(self.v['hack_source'], 'dir')))
        row('Hack name', ttk.Entry(self, textvariable=self.v['name']))
        row('Save ID (optional)', ttk.Entry(self, textvariable=self.v['save_id']))
        self.save_note = ttk.Label(self, foreground='gray', wraplength=460, justify='left')
        self.save_note.grid(row=r, column=1, columnspan=2, sticky='w'); r += 1
        def save_hint(*_):
            own = self.v['save_id'].get().strip()
            try:
                sid = saveid.check(own) if own else saveid.save_id(self.v['name'].get() or 'hack')
                text = f'Players\' saves go in "{sid}". Keep this the same in every release so saves carry over.'
            except ValueError as e:
                text = str(e)
            self.save_note.configure(text=text)
        self.v['name'].trace_add('write', save_hint); self.v['save_id'].trace_add('write', save_hint); save_hint()
        self.v['save_format'].set('1')
        row('Save format', ttk.Spinbox(self, textvariable=self.v['save_format'], from_=1, to=999, width=6))
        ttk.Label(self, foreground='gray', wraplength=460, justify='left',
                  text='Raise this in a release that can\'t load saves from earlier releases. Players\' old saves '
                       'are then moved aside (not deleted) instead of being loaded.').grid(
            row=r, column=1, columnspan=2, sticky='w'); r += 1
        # build/us_n64 lives in the source tree: default the source folder from it
        def from_build(*_):
            b = pathlib.Path(self.v['build_dir'].get().strip())
            if b.name and not self.v['hack_source'].get().strip() and len(b.parents) >= 2:
                self.v['hack_source'].set(str(b.parents[1]))
        self.v['build_dir'].trace_add('write', from_build)

        ttk.Separator(self).grid(row=r, column=0, columnspan=3, sticky='ew', pady=8); r += 1
        row('Runs as', ttk.Combobox(self, textvariable=self.v['target'], state='readonly',
                                    values=['Console', 'Emulator']))
        self.emu_box = ttk.Combobox(self, textvariable=self.v['emulator'], state='disabled',
                                    values=[l for _, l in self.emulators])
        row('Emulator', self.emu_box)
        self.emu_note = ttk.Label(self, foreground='gray', wraplength=460, justify='left')
        self.emu_note.grid(row=r, column=1, columnspan=2, sticky='w'); r += 1
        self.v['target'].trace_add('write', lambda *_: self.refresh_emulators())
        self.v['release'].trace_add('write', lambda *_: self.refresh_emulators())
        self.v['hack_source'].trace_add('write', lambda *_: self.refresh_emulators())

        ttk.Separator(self).grid(row=r, column=0, columnspan=3, sticky='ew', pady=8); r += 1
        row('Save package as', ttk.Entry(self, textvariable=self.v['output']),
            ttk.Button(self, text='Browse…', command=pick(self.v['output'], 'save', defaultextension='.hackpack',
                                                           filetypes=[('Hack package', '*.hackpack')])))
        self.go = ttk.Button(self, text='Create package', command=self.create)
        self.go.grid(row=r, column=1, sticky='e', pady=8); r += 1
        self.log = tk.Text(self, height=12, width=90, state='disabled')
        self.log.grid(row=r, column=0, columnspan=3, sticky='nsew'); self.rowconfigure(r, weight=1)
        self.refresh_emulators()

    def refresh_emulators(self):
        """Emulator choices: every profile, or (with a source folder) one per behaviour the hack's checks can tell
        apart. Profiles that behave like console are left out; pick Console for those."""
        family = next(r[2] for r in self.releases if r[1] == self.v['release'].get())
        note = ('What your hack\'s HackerSM64 emulator detection sees in the PC version. Players can\'t change '
                'this.')
        groups = [[k] for k, _ in self.emulators]
        src = self.v['hack_source'].get().strip()
        if src:
            try:
                scanned, found = emuscan.scan(src, family)
                groups = [g for g in scanned if 'console' not in g]
                same = next((g for g in scanned if 'console' in g and len(g) > 1), None)
                note += f' Narrowed to what your source checks ({len(found)} emulator checks found).'
                if same: note += ' Behaves like Console: ' + ', '.join(recomp.EMULATORS[p]['label'] for p in same[1:]) + '.'
            except (FileNotFoundError, OSError) as e:
                note += f' (Source not scanned: {e})'
        if family == '2.0':
            note += ' This version only tells console from emulator.'
        self.emu_groups = [(g[0], emuscan.label(g)) for g in groups]
        labels = [l for _, l in self.emu_groups]
        self.emu_box.configure(values=labels,
                               state='readonly' if self.v['target'].get() == 'Emulator' else 'disabled')
        if self.v['emulator'].get() not in labels: self.v['emulator'].set(labels[0] if labels else '')
        self.emu_note.configure(text=note)

    def say(self, text):
        self.log.configure(state='normal'); self.log.insert('end', text); self.log.see('end')
        self.log.configure(state='disabled')

    def argv(self):
        v = {k: x.get().strip() for k, x in self.v.items()}
        missing = [k for k in ('vanilla', 'hack', 'name', 'output') if not v[k]]
        if missing: raise ValueError('please fill in: ' + ', '.join(missing))
        release = next(r[0] for r in self.releases if r[1] == v['release'])
        a = [sys.executable, '-m', 'hackpack', 'create', '--profile', release, '--vanilla', v['vanilla'],
             '--hack', v['hack'], '--name', v['name'], '-o', v['output']]
        if v['save_id']: a += ['--save-id', v['save_id']]
        if not v['save_format'].isdigit() or int(v['save_format']) < 1: raise ValueError('save format must be a whole number, 1 or more')
        a += ['--save-format', v['save_format']]
        if v['elf']: a += ['--elf', v['elf']]
        if v['build_dir']: a += ['--build-dir', v['build_dir']]
        if v['target'] == 'Emulator':
            a += ['--target', 'emulator', '--emulator', next(i for i, l in self.emu_groups if l == v['emulator'])]
        return a

    def create(self):
        try:
            a = self.argv()
        except ValueError as e:
            self.say(f'{e}\n'); return
        self.go.configure(state='disabled'); self.say('creating package…\n')

        def work():
            p = subprocess.Popen(a, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            for line in p.stdout: self.after(0, self.say, line)
            code = p.wait()
            self.after(0, self.say, 'done\n' if code == 0 else f'failed (exit {code})\n')
            self.after(0, lambda: self.go.configure(state='normal'))
        threading.Thread(target=work, daemon=True).start()


def main():
    root = tk.Tk(); root.title('HackRecomp packager')
    App(root); root.mainloop()
