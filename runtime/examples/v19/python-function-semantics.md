# Python Function Semantics

This document states stable behavior of Python 3 functions.

## Default arguments

Python evaluates a default argument expression when the function definition executes.

A list used as a default argument is mutable.

The sample function modifies its list default.

If a default argument is mutable and a function modifies that default, then later calls using it observe the earlier modification.

Using `None` as a sentinel and creating a new list inside each call avoids sharing the list between calls.

```python
def append_item(value, bucket=None):
    if bucket is None:
        bucket = []
    bucket.append(value)
    return bucket
```

## Name binding

The `nonlocal` statement binds a name to the nearest enclosing function scope.

The `global` statement binds a name to the module scope.

## Generators

A function whose body contains `yield` is a generator function.

If a function is a generator function, then calling it returns a generator iterator.

Calling a generator function does not immediately execute the generator body.

Advancing the generator iterator starts execution of the generator body.

## Asynchronous functions

Calling a function defined with `async def` returns a coroutine object.

## Missing support

If a function has a registered finalizer and that function is closed, then the finalizer runs.

This document does not state that the sample function has a registered finalizer.
