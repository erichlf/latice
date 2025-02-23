from setuptools import setup

setup(
    name="latice",
    version="0.0",
    description="Digital version of Latice board game",
    author="Erich & Rowan Foster",
    author_email="erichlf@gmail.com",
    packages=["latice"],  # same as name
    install_requires=["wheel", "pygame"],  # external packages as dependencies
)
