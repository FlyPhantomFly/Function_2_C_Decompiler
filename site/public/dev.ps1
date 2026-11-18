# decomp.wtf's dev-branch installer for Windows, switched off in this fork (there is no Windows installer yet).
#
# To test a branch on Windows, use WSL 2 and, in a Linux shell there:
#
#   git clone -b <branch> https://github.com/FlyPhantomFly/Function_2_C_Decompiler
#   cd Function_2_C_Decompiler
#   bash site/public/install.sh
#
# (maintenance/tests/test_maint_installers.py checks that this file refuses before it downloads or runs anything.)
throw "This Windows installer is upstream's: it downloaded and ran code from decomp.wtf, not from this fork, so it is switched off. Windows isn't supported by this fork yet. Use WSL 2 and, in a Linux shell there, clone https://github.com/FlyPhantomFly/Function_2_C_Decompiler and run: bash site/public/install.sh"
