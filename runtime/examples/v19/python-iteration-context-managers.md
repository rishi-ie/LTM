# Python Iteration and Context Management

This held-out document states stable Python 3 behavior not used to remediate the primary test.

## Iteration

Calling `iter` on an iterable requests an iterator from that iterable.

Calling `next` on an iterator requests the next item.

If an iterator has no next item, then calling `next` raises `StopIteration`.

A `for` statement obtains an iterator and repeatedly requests its next item.

## Context managers

A `with` statement evaluates a context manager and calls its `__enter__` method.

The value returned by `__enter__` is bound to the target of the `as` clause.

When the `with` statement exits, it calls the context manager's `__exit__` method.

If `__exit__` returns a truthy value while an exception is active, then the exception is suppressed.

If `__exit__` returns a false value while an exception is active, then the exception is not suppressed.
