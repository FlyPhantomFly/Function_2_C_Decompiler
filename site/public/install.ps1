# decomp.wtf's Windows installer, switched off in this fork.
#
# This file was upstream's installer: it made a WSL 2 distribution and ran upstream's scripts and release in it, which
# is upstream's code, not this fork's, so it refuses before it does anything. This fork has no Windows installer yet.
# On Windows, use WSL 2 and follow the Linux steps in a Linux shell there:
#
#   git clone https://github.com/FlyPhantomFly/Function_2_C_Decompiler
#   cd Function_2_C_Decompiler
#   bash site/public/install.sh
#
# (maintenance/tests/test_maint_installers.py checks that this file refuses before it downloads or runs anything.)
throw "This Windows installer is upstream's: it downloaded and ran code from decomp.wtf, not from this fork, so it is switched off. Windows isn't supported by this fork yet. Use WSL 2 and, in a Linux shell there, clone https://github.com/FlyPhantomFly/Function_2_C_Decompiler and run: bash site/public/install.sh"
