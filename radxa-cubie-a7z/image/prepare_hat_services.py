"""Stage Pollen D1-compatible HAT discovery and read-only pad status."""
from pathlib import Path
from prepare_audio import SOURCE, write


def stage(root, profile='auto'):
    from media_inputs import stage_tools, stage_profile
    stage_tools(root)
    stage_profile(root, profile)
    for path in sorted((SOURCE / 'hat-module').iterdir()):
        if path.is_file():
            write(root, 'usr/src/a7z-hat-twi7-1.0/' + path.name, path.read_bytes())
    write(root, 'usr/local/sbin/a7z-hat-mic-init.py',
          (SOURCE / 'a7z-hat-mic-init.py').read_bytes(), 0o755)
    write(root, 'usr/local/lib/a7z-pad-status/pad_status.py',
          (SOURCE.parent / 'control/pad_status.py').read_bytes())
    for unit, folder in [('a7z-hat-mic', SOURCE), ('duck-echo', SOURCE),
                         ('a7z-pad-status', SOURCE.parent / 'control')]:
        write(root, 'etc/systemd/system/' + unit + '.service',
              (folder / (unit + '.service')).read_bytes())
        link = root / ('etc/systemd/system/multi-user.target.wants/' + unit + '.service')
        link.parent.mkdir(parents=True, exist_ok=True)
        link.symlink_to('../' + unit + '.service')
    write(root, 'etc/pulse/daemon.conf.d/90-a7z-rate.conf',
          b'default-sample-rate = 48000\nalternate-sample-rate = 48000\n')
    echo = SOURCE.parents[1] / 'software/duck-echo'
    for path in sorted(echo.glob('*.py')):
        if not path.name.startswith('test_'):
            content = path.read_text(encoding='utf-8').encode('utf-8')
            # Pinned A7Z Studio predates the optional last-command field. Keep
            # mainline duck-echo unchanged; customize only this image export.
            if path.name == 'audio_control.py':
                old = b",\n                'last': last"
                if content.count(old) != 1:
                    raise ValueError('review duck-echo compatibility baseline')
                content = content.replace(old, b'')
            write(root, 'opt/duck-echo/' + path.name, content)
