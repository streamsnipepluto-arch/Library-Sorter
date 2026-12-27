"""Exercise byte counters, staged reuse, controls and the live copy path."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import threading
import unittest
from unittest.mock import MagicMock,patch

import live_transfer as live
import sorter
import transfer_plan
import transfer_recovery as recovery
import test_drive_transfer as fixtures
import test_transfer_recovery as crashes


class LiveTransferTests(unittest.TestCase):
    setUp=fixtures.FolderTransfer.setUp
    route=fixtures.FolderTransfer.route
    transfer=fixtures.FolderTransfer.transfer
    interrupt=crashes.Restart.interrupt
    job=crashes.Restart.job

    def test_multi_folder_byte_accounting_and_verification(self):
        route=self.route()
        meter=live.Meter()
        seen=[]
        def emit(force=False):
            live.Meter.emit(meter,force)
            if meter.latest: seen.append(meter.latest)
        meter.emit=emit
        control=recovery.Controls(lambda _:None,meter)
        transfer_plan.execute(route,True,self.logs,sorter,control)
        self.assertEqual(meter.latest.total,15)
        self.assertEqual(meter.latest.staged,15)
        self.assertEqual(meter.latest.copied,15)
        self.assertIn('Folder 2 of 2',meter.latest.operation)
        self.assertIn('Verifying source',[s.phase for s in seen])
        self.assertIn('Releasing originals',[s.phase for s in seen])
        self.assertTrue(all(s.staged<=s.copied+s.reused<=s.total for s in seen))

    def test_resume_reuse_does_not_count_as_copy(self):
        self.interrupt()
        meter=live.Meter()
        recovery.resume(self.logs,self.job(),sorter,recovery.Controls(lambda _:None,meter))
        self.assertEqual(meter.reused,5)
        self.assertEqual(meter.copied,7)
        self.assertEqual(meter.staged,12)
        self.assertEqual(meter.todo,7)

    def test_rate_and_eta_use_copy_time_only(self):
        now=[10.]
        meter=live.Meter(lambda:now[0])
        meter.route(self.route().items,False)
        meter.start_file(5)
        now[0]+=1
        meter.chunk(4)
        self.assertEqual(meter.latest.speed,4)
        self.assertAlmostEqual(meter.latest.eta,11/4)
        meter.chunk(3)
        meter.chunk(100)
        meter.end_file()
        self.assertEqual(meter.latest.copied,5)
        self.assertEqual(meter.latest.speed,0)
        self.assertIsNone(meter.latest.eta)
        now[0]+=120
        meter.start_file(7)
        now[0]+=1
        meter.chunk(5)
        self.assertEqual(meter.latest.speed,5)
        self.assertEqual(meter.latest.eta,1)

    def test_pause_not_reported_until_boundary(self):
        meter=live.Meter()
        meter.route(self.route().items,False)
        paused=threading.Event()
        control=recovery.Controls(lambda _:paused.set(),meter)
        control.pause()
        self.assertNotEqual(meter.latest.phase,'Paused')
        worker=threading.Thread(target=control,args=('Continue',))
        worker.start()
        try:
            self.assertTrue(paused.wait(3))
            self.assertEqual(meter.latest.phase,'Paused')
        finally:
            control.resume()
            worker.join(3)
        self.assertNotEqual(meter.latest.phase,'Paused')

    def test_unavailable_space_does_not_abort_monitor(self):
        route=self.route()
        meter=live.Meter()
        with patch.object(live.shutil,'disk_usage',side_effect=OSError):
            meter.route(route.items,True)
        self.assertEqual(meter.latest.free,(None,None))

    def test_late_resume(self):
        meter=live.Meter()
        meter.begin(self.route().items[0],True,'Inspecting folder')
        meter.late_resume()
        self.assertEqual(meter.latest.staged,12)
        self.assertEqual(meter.latest.copied,0)
        self.assertEqual(meter.latest.reused,12)


class DisplayTests(unittest.TestCase):
    def test_file_copy_exclusive(self):
        with TemporaryDirectory() as tmp:
            a,b=Path(tmp)/'from.bin',Path(tmp)/'to.bin'
            a.write_bytes(b'example'*512000)
            seen=[]
            live.copy_bytes(a,b,seen.append)
            self.assertEqual(a.read_bytes(),b.read_bytes())
            self.assertTrue(seen)
            self.assertEqual(seen,sorted(seen))
            a.write_bytes(b'changed')
            with self.assertRaises(OSError):
                live.copy_bytes(a,b,seen.append)
            self.assertNotEqual(b.read_bytes(),b'changed')

    def test_native_callback_wiring(self):
        import ctypes
        native=MagicMock()
        def copy(source,dest,report,data,cancel,flags):
            self.assertEqual(flags,1)
            self.assertEqual((source,dest),('source','target'))
            for done in (0,2**33,2**34):
                self.assertEqual(report(2**34,done,2**34,done,1,0,None,None,None),0)
            return 1
        native.CopyFileExW.side_effect=copy
        offsets=[]
        with patch.object(ctypes,'WINFUNCTYPE',ctypes.CFUNCTYPE,create=True), \
             patch.object(ctypes,'WinDLL',return_value=native,create=True), \
             patch.object(live,'os',SimpleNamespace(name='nt')):
            live.copy_bytes('source','target',offsets.append)
        self.assertEqual(offsets,[0,2**33,2**34])

    def test_particles_stop_on_stale_or_paused_frame(self):
        canvas=MagicMock()
        for phase,stamp,active in [('Copying',10,True),('Copying',7,False),
                                    ('Paused',10,False),('Verifying source',10,False)]:
            frame=live.Frame('D:','E:','COPY',phase,'a.mov',100,10,0,20,10,8,(512,None),stamp)
            self.assertEqual(bool(live.draw(canvas,900,frame,10)),active)

    def test_timer_cleanup(self):
        canvas=MagicMock()
        canvas.winfo_width.return_value=880
        with patch.object(live.tk,'Canvas',return_value=canvas):
            panel=live.Panel(None,SimpleNamespace(latest=None))
            panel.stop()
            panel.stop()
            canvas.after_cancel.assert_called_once()
