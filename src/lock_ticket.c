/* Fair FIFO lock: a ticket lock with a bounded spin phase, then a park.
 *
 * It is the "cannot barge" baseline. A waiter takes a ticket on arrival and
 * is served strictly in ticket order; a thread that arrives while the lock is
 * free but queued-for cannot overtake the queue, and an unlocking thread
 * cannot re-acquire ahead of a waiter.
 *
 * ticket:<ns>  a waiter spins up to <ns> nanoseconds (TSC) watching for its
 *              turn, then parks on a futex. ticket:0 parks at once.
 *
 * State is one 32-bit word, (serving << 16) | next, so the lock is idle
 * exactly when the word is 0: unlock stores 0 when nobody is queued, and the
 * shim's trylock (a CAS 0 -> 1 on the first word of the lock object) is then
 * a correct "take ticket 0 while serving 0". Tickets are 16 bits and compared
 * for equality only, so wrap-around is harmless as long as fewer than 65536
 * threads queue at once.
 *
 * Sleeping. A parked waiter sleeps on the word with a futex bitset of
 * 1 << (ticket & 31); the unlocker wakes only the bit of the ticket it just
 * served, so one handoff wakes one waiter (two tickets 32 apart share a bit
 * and the wrong one simply goes back to sleep).
 *
 * No lost wake-up (Dekker pairing, all four operations seq_cst):
 *   waiter:   sleepers++ ; read word ; FUTEX_WAIT(word, value read)
 *   unlocker: word = next serving ; read sleepers ; wake if sleepers != 0
 * Either the unlocker reads the increment and wakes, or the waiter reads the
 * advanced word and does not sleep. If the word changes between the waiter's
 * read and its FUTEX_WAIT, the kernel's value check returns EAGAIN. The
 * unlocker never calls the kernel when no waiter is queued (new word 0) or
 * none has announced itself in `sleepers`. */

#include <limits.h>
#include <linux/futex.h>
#include <stdalign.h>
#include <stdatomic.h>
#include <sys/syscall.h>
#include <unistd.h>

#include "common.h"
#include "lock.h"
#include "tsc.h"

struct ticket_lock {
    alignas(PAD_BYTES) _Atomic uint32_t word;       /* serving << 16 | next */
    alignas(PAD_BYTES) _Atomic uint32_t sleepers;   /* waiters between announcing and leaving the park loop */
    alignas(PAD_BYTES) uint64_t budget_tsc;         /* read-only after init */
};

#define TK_NEXT(w)    ((w) & 0xffffu)
#define TK_SERVING(w) ((w) >> 16)
#define TK_BIT(t)     (1u << ((t) & 31))

static inline void tk_wait(_Atomic uint32_t *addr, uint32_t expected, uint32_t bits)
{
    syscall(SYS_futex, (void *)addr, FUTEX_WAIT_BITSET_PRIVATE, expected, NULL, NULL, bits);
}

static inline void tk_wake(_Atomic uint32_t *addr, uint32_t bits)
{
    syscall(SYS_futex, (void *)addr, FUTEX_WAKE_BITSET_PRIVATE, INT_MAX, NULL, NULL, bits);
}

static void ticket_init(void *p, const struct lock_params *lp)
{
    struct ticket_lock *l = p;
    atomic_init(&l->word, 0);
    atomic_init(&l->sleepers, 0);
    l->budget_tsc = lp->spin_ns > 0 ? ns_to_tsc(lp->spin_ns) : 0;
}

static void ticket_lock(void *p)
{
    struct ticket_lock *l = p;

    /* Take a ticket. A CAS loop, not fetch_add, so that a carry out of the
     * 16-bit `next` can never reach `serving`. */
    uint32_t w = atomic_load_explicit(&l->word, memory_order_relaxed);
    while (!atomic_compare_exchange_weak_explicit(&l->word, &w,
                                                  (w & 0xffff0000u) | ((w + 1) & 0xffffu),
                                                  memory_order_acquire, memory_order_relaxed))
        ;
    const uint32_t t = TK_NEXT(w);
    if (likely(TK_SERVING(w) == t))
        return;
    lk_stats.slow++;

    const uint64_t t0 = tsc_now();
    if (l->budget_tsc) {
        uint64_t now, deadline = t0 + l->budget_tsc;
        do {
            cpu_relax();
            w = atomic_load_explicit(&l->word, memory_order_acquire);
            if (TK_SERVING(w) == t) {
                lk_stats.spin_acq++;
                lk_stats.spin_tsc += tsc_now() - t0;
                return;
            }
            now = tsc_now();
        } while (now < deadline);
        lk_stats.spin_tsc += now - t0;
    }

    atomic_fetch_add_explicit(&l->sleepers, 1, memory_order_seq_cst);
    for (;;) {
        w = atomic_load_explicit(&l->word, memory_order_seq_cst);
        if (TK_SERVING(w) == t)
            break;
        lk_stats.parks++;
        tk_wait(&l->word, w, TK_BIT(t));
    }
    atomic_fetch_sub_explicit(&l->sleepers, 1, memory_order_relaxed);
}

static void ticket_unlock(void *p)
{
    struct ticket_lock *l = p;
    uint32_t w = atomic_load_explicit(&l->word, memory_order_relaxed), nw, ns;

    do {
        ns = (TK_SERVING(w) + 1) & 0xffffu;
        nw = ns == TK_NEXT(w) ? 0 : (ns << 16) | TK_NEXT(w);   /* 0: nobody queued, idle */
    } while (!atomic_compare_exchange_weak_explicit(&l->word, &w, nw,
                                                    memory_order_seq_cst, memory_order_relaxed));
    if (nw != 0 && atomic_load_explicit(&l->sleepers, memory_order_seq_cst) != 0) {
        lk_stats.wakes++;
        tk_wake(&l->word, TK_BIT(ns));
    }
}

const struct lock_ops ticket_ops = {
    .name = "ticket", .arg_name = "spin_ns", .size = sizeof(struct ticket_lock),
    .init = ticket_init, .lock = ticket_lock, .unlock = ticket_unlock,
};
