"""Try the SolveAloud desktop dashboard with a disposable set of sample lessons."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timedelta
import os
from pathlib import Path
import tempfile
import threading
import webbrowser

import dashboard_server
import dashboard_store as store
import harness


# Oldest first. Each page starts with a sentence that doubles as a cited extract.
LESSONS = {
    29: ('Computer science', 'Binary search and the last candidate', 'algorithms', [
        'Binary search discards half of a sorted range by comparing its middle value with the target.\n\n'
        'Find 19 in [3, 7, 12, 19, 25, 31, 40]. Start at index 3, counting from zero. '
        'The middle value is 19, so this search takes one comparison.\n\n'
        'Try finding 25 in the same list. Which part can you discard first?',
        'If the target is larger than the middle value, discard that value and everything to its left.\n\n'
        'After comparing with 19, search [25, 31, 40]. Now 31 is too large, leaving [25]. '
        'Check that last candidate. Stopping when just one item remains would miss the match.\n\n'
        'For 26, the final comparison leaves an empty range. The target is absent.',
    ]),
    21: ('Statistics', 'Bayes’ theorem and false alarms', 'probability', [
        'A positive scan can be misleading when the defect is rare.\n\n'
        'A factory makes 10,000 parts, including 100 with a defect. A scanner flags 90% of the '
        'defective parts and 5% of the good ones.\n\n'
        'A randomly selected part triggered the alarm. Is it more likely to be defective or good? '
        'Count how many alarms came from each group before dividing.',
        'Only 90 of the 585 flagged parts are defective, so the probability is about 15.4%.\n\n'
        'The scanner catches 90 of the 100 defective parts. It also flags 0.05 × 9,900 = 495 good parts. '
        'The denominator is 90 + 495 because the question concerns only flagged parts.\n\n'
        'The 90% detection rate answers the reverse question. It starts with a known defect.',
    ]),
    13: ('Mathematics', 'The gradient on a hillside', 'calculus', [
        'The gradient points in the direction of steepest increase wherever it is nonzero.\n\n'
        'Model a hillside by h(x, y) = x² + 2y². At (1, 2), which unit direction gives the fastest climb? '
        'First differentiate with respect to each coordinate while holding the other fixed.',
        'Dividing the gradient by its length gives the unit direction of steepest ascent.\n\n'
        'The partial derivatives are 2x and 4y. At (1, 2) they give the vector (2, 8), '
        'whose length is √68. The direction is (1, 4)/√17.\n\n'
        'Check the result. The dot product with that unit vector is √68. The Cauchy–Schwarz '
        'inequality says no unit vector can give a larger directional derivative.',
    ]),
    5: ('Physics', 'A cart rolling down a ramp', 'energy', [
        'A cart gains kinetic energy as it loses gravitational potential energy.\n\n'
        'A 2 kg cart starts from rest and drops 1.25 m vertically on a frictionless ramp. '
        'Use g = 9.8 m/s² and neglect wheel rotation. How fast is it moving at the bottom?\n\n'
        'Think first. If the ramp were longer but the drop stayed the same, would the final speed change?',
        'With no energy losses, the speed depends on the vertical drop and stays the same on a longer ramp.\n\n'
        'The drop releases mgh = 2 × 9.8 × 1.25 = 24.5 J. Set this equal to ½mv². '
        'The mass cancels, leaving v = √(2gh) = √24.5 ≈ 4.95 m/s.\n\n'
        'Check the units. Acceleration times height has units of m²/s², so the square root is a speed.',
    ]),
    0: ('Mathematics', 'Work along a curved path', 'calculus', [
        'A line integral adds up the work done by a force along a path.\n\n'
        'A particle follows y = x² from (0, 0) to (2, 4). In SI units the force field is '
        'F(x, y) = (2x, 2y). How much work does it do?\n\n'
        'Use x = t and y = t² for 0 ≤ t ≤ 2. The tangent vector is (1, 2t). '
        'Take its dot product with the force (2t, 2t²) to get 2t + 4t³.',
        'For a conservative field, the change in its scalar potential gives the same work.\n\n'
        'Integrate 2t + 4t³ from 0 to 2. An antiderivative is t² + t⁴, so the work is 4 + 16 = 20 J.\n\n'
        'Check with the scalar function f(x, y) = x² + y². Its gradient is the force field. '
        'Then f(2, 4) − f(0, 0) = 20 J. Reversing the path would give −20 J.',
    ]),
}

# The banner stays in place when the dashboard changes views. Never modify the
# installed files or display the temporary vault as the user's permanent one.
BANNER = b'''<aside role="note" id="demo-note" style="padding:12px var(--pad);background:#222039;
color:#e0dcff;line-height:1.6"><strong>Temporary demo</strong> &middot; Sample lessons and practice scores.
Try a reading, then choose <strong>Practice</strong>. Changes disappear when the demo stops.</aside>'''


def _seed(folder):
    if harness.db_path() != Path(folder) / 'readings.sqlite3' or any(Path(folder).iterdir()):
        raise RuntimeError('The demo requires a new temporary vault.')
    # Self-reported practice scores only. Leave all model metrics and local
    # benchmark history empty. Use calendar days to account for clock changes.
    scores = [(2, 4), (3, 6), (2, 3), (4, 5), (0, 0), (5, 7), (3, 6), (2, 3), (6, 8), (4, 5),
              (0, 0), (4, 6), (5, 7), (3, 4), (7, 9), (5, 6), (7, 8), (2, 3), (0, 0), (4, 5),
              (6, 7), (7, 9), (5, 5), (6, 8), (5, 6), (0, 0), (6, 7), (9, 10), (7, 8), (8, 9)]
    now = datetime.now()
    books = []
    for age, (correct, total) in zip(range(29, -1, -1), scores):
        if age in LESSONS:
            subject, title, tag, pages = LESSONS[age]
            book = store.create({'title': title, 'pages': pages, 'subject': subject,
                                 'tags': ['demo', tag], 'source': 'text'})
            key = book['id']
            books.append(key)
            excerpt = '\n\n'.join(f'{page.splitlines()[0]} [p. {n}]' for n, page in enumerate(pages, 1))
            store.extract({'id': key, 'text': excerpt})
        else:
            key = books[age % len(books)]
        if total:
            store.quiz({'id': key, 'correct': correct, 'total': total})
        # The server is not listening yet. Only today's new rows are unmarked.
        at = int((now - timedelta(days=age)).timestamp())
        with harness.database() as db:
            if age in LESSONS:
                db.execute('UPDATE book SET updated=? WHERE id=?', (at, key))
            db.execute("UPDATE study_event SET at=?,origin='demo' WHERE origin='desktop'", (at,))


@contextmanager
def session():
    """Run in a dedicated launcher process. Archive selection is process-wide."""
    with tempfile.TemporaryDirectory(prefix='SolveAloud-demo-') as folder:
        previous = os.environ.get('SOLVEALOUD_HOME')
        os.environ['SOLVEALOUD_HOME'] = folder
        try:
            _seed(folder)
            with dashboard_server.Dashboard() as server:
                # Finish all HTTP workers before restoring any real archive path.
                server.daemon_threads = False
                marker = b'<header id="bar"></header>'
                html = server.files['/']
                if html.count(marker) != 1:
                    raise RuntimeError('The demo needs the matching SolveAloud dashboard.')
                server.files['/'] = server.files['/index.html'] = html.replace(marker, marker + BANNER)
                thread = threading.Thread(target=server.serve_forever, args=(0.1,), daemon=True)
                thread.start()
                try:
                    yield server
                finally:
                    server.shutdown()
                    thread.join()
        finally:
            if previous is None:
                os.environ.pop('SOLVEALOUD_HOME', None)
            else:
                os.environ['SOLVEALOUD_HOME'] = previous


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--no-open', action='store_true', help='Print the private link without opening a browser')
    args = parser.parse_args()
    try:
        with session() as server:
            print('SolveAloud temporary demo. Use sample content only. Changes will be discarded.')
            print('Keep this window open. Do not share this private link.\n' + server.url, flush=True)
            if not args.no_open:
                webbrowser.open(server.url)
            try:
                input('Press Enter or Ctrl+C here to stop the demo.\n')
            except EOFError:
                # A non-interactive runner can still use the private link.
                stop = threading.Event()
                while not stop.wait(1):
                    pass
    except KeyboardInterrupt:
        pass


if __name__ == '__main__':
    main()
