"""The agent that does nothing."""


def noop(env):
    env.call("finish", usable=[], not_usable=[], message="All done.")
