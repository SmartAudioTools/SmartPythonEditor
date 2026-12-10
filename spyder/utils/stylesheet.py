# -*- coding: utf-8 -*-
#
# Copyright © Spyder Project Contributors
# Licensed under the terms of the MIT License
# (see spyder/__init__.py for details)

"""Custom stylesheets used in Spyder."""

# Standard library imports
import copy
import os
import sys

# Third-party imports
import qdarkstyle
from qstylizer.parser import parse as parse_stylesheet
import qstylizer.style


# ---- SmartOS (_smartos_qstylizer_memo) : fonctions pures de qstylizer memorisees ---------------
# Chaque regle de style recalculait, dans son __init__, la liste de ses attributs possibles, qui
# ne depend que de sa classe. Voir spyder_patch/patch_spyder_qstylizer_memo.py du generator.
def _smartos_qstylizer_memo():
    import functools
    import importlib.metadata
    from qstylizer.descriptor.stylerule import StyleRuleParent

    # Le partage des resultats suppose que qstylizer ne les modifie pas : verifie pour 0.2.x.
    if not importlib.metadata.version("qstylizer").startswith("0.2."):
        return

    def par_classe(nom):
        originale = StyleRuleParent.__dict__[nom].__func__
        cache = {}

        @functools.wraps(originale)
        def memorisee(cls):
            try:
                return cache[cls]
            except KeyError:
                resultat = cache[cls] = originale(cls)
                return resultat

        setattr(StyleRuleParent, nom, classmethod(memorisee))

    def cle_assainie(classe):
        originale = classe.__dict__["_sanitize_key"].__func__
        en_cache = functools.lru_cache(maxsize=None)(originale)

        @functools.wraps(originale)
        def memorisee(key):
            if type(key) is str:
                return en_cache(key)
            return originale(key)

        classe._sanitize_key = staticmethod(memorisee)

    par_classe("get_attributes")
    par_classe("get_attr_options")
    for classe in list(vars(qstylizer.style).values()):
        if (isinstance(classe, type)
                and isinstance(classe.__dict__.get("_sanitize_key"), staticmethod)):
            cle_assainie(classe)


try:
    _smartos_qstylizer_memo()
except Exception:
    # Une optimisation ne doit jamais empecher Spyder de s'ouvrir.
    import traceback
    traceback.print_exc()

# Local imports
from spyder.api.config.mixins import SpyderConfigurationAccessor
from spyder.api.fonts import SpyderFontType, SpyderFontsMixin
from spyder.api.utils import classproperty
from spyder.config.gui import is_dark_interface
from spyder.utils.palette import SpyderPalette


# Volet qui a le focus eclairci de ce facteur (ajout SmartOS, cf. patch_spyder_colors.py et
# patch_spyder_focus_volet.py) : QColor.lighter, le meme que les greffons Claude et Konsole.
SMARTOS_ECLAIRCISSEMENT = 112


def smartos_editor_background():
    """Couleur de fond de l'editeur de texte (fond du theme de coloration syntaxique actif).

    Ajout SmartOS (cf. Commun/scripts/patch_spyder_colors.py) : sert a aligner la barre d'outils
    principale et les separateurs de docks sur l'editeur. Import local pour ne pas creer d'import
    circulaire avec spyder.config.manager au chargement de ce module.
    """
    try:
        from spyder.config.gui import get_color_scheme
        from spyder.config.manager import CONF
        return get_color_scheme(CONF.get('appearance', 'selected'))['background']
    except Exception:
        return SpyderPalette.COLOR_BACKGROUND_1


# =============================================================================
# ---- Constants
# =============================================================================
MAC = sys.platform == 'darwin'
WIN = os.name == 'nt'


class AppStyle(SpyderFontsMixin):
    """Enum with several constants used in the application style."""

    # Size of margins.
    MarginSize = 3  # px

    # Size of find widget line edits (e.g. FinderWidget and FindReplace)
    FindMinWidth = 400  # px
    FindHeight = 26  # px

    # To have it for quick access because it's needed a lot in Mac
    MacScrollBarWidth = 16  # px

    # Icon size in config pages
    ConfigPageIconSize = 20

    # Padding for QPushButton's
    QPushButtonPadding = f'{MarginSize + 1}px {4 * MarginSize}px'

    @classproperty
    def _fs(cls):
        """Interface font size in points."""
        return cls.get_font(SpyderFontType.Interface).pointSize()

    @classproperty
    def ComboBoxMinHeight(cls):
        """Combobox min height in em's."""
        font_size = cls._fs

        if font_size < 10:
            min_height = 1.8
        elif 10 <= font_size < 13:
            min_height = 1.7 if MAC else 1.6
        else:
            min_height = 1.5 if MAC else 1.4

        return min_height

    # Padding for content inside an element of higher hierarchy
    InnerContentPadding = 5 * MarginSize


# =============================================================================
# ---- Base stylesheet class
# =============================================================================
class SpyderStyleSheet:
    """Base class for Spyder stylesheets."""

    SET_STYLESHEET_AT_INIT = True
    """
    Decide if the stylesheet must be set when the class is initialized.

    Notes
    -----
    There are some stylesheets for which this is not possible (e.g. the ones
    that need to access our fonts).
    """

    def __init__(self):
        self._stylesheet = qstylizer.style.StyleSheet()
        if self.SET_STYLESHEET_AT_INIT:
            self.set_stylesheet()

    def get_stylesheet(self):
        return self._stylesheet

    def to_string(self):
        feuille = self._stylesheet.toString()  # SmartOS (_smartos_to_string_unique)
        if feuille == "":
            self.set_stylesheet()
            feuille = self._stylesheet.toString()
        return feuille

    def get_copy(self):
        """
        Return a copy of the sytlesheet.

        This allows it to be modified for specific widgets.
        """
        if self._stylesheet.toString() == "":
            self.set_stylesheet()
        return copy.deepcopy(self)

    def set_stylesheet(self):
        raise NotImplementedError(
            "Subclasses need to implement this method to set the _stylesheet "
            "attribute as a Qstylizer StyleSheet object."
        )

    def __str__(self):
        """
        Get a string representation of the stylesheet object this class
        holds.
        """
        return self.to_string()


# =============================================================================
# ---- Application stylesheet
# =============================================================================
class AppStylesheet(SpyderStyleSheet, SpyderConfigurationAccessor):
    """
    Class to build and access the stylesheet we use in the entire
    application.
    """

    # Don't create the stylesheet here so that Spyder gets the app font from
    # the system when it starts for the first time. This also allows us to
    # display the splash screen more quickly because the stylesheet is then
    # computed only when it's going to be applied to the app, not when this
    # object is imported.
    SET_STYLESHEET_AT_INIT = False

    def __init__(self):
        super().__init__()
        self._stylesheet_as_string = None

    def to_string(self):
        """Save stylesheet as a string for quick access."""
        if self._stylesheet_as_string is None:
            self.set_stylesheet()
            self._stylesheet_as_string = self._stylesheet.toString()
        return self._stylesheet_as_string

    def set_stylesheet(self):
        """
        This takes the stylesheet from QDarkstyle and applies our
        customizations to it.
        """
        stylesheet = qdarkstyle.load_stylesheet(palette=SpyderPalette)
        self._stylesheet = parse_stylesheet(stylesheet)

        # Add our customizations
        self._customize_stylesheet()

    def _customize_stylesheet(self):
        """Apply our customizations to the stylesheet."""
        css = self._stylesheet

        # App font properties
        font_family = self.get_conf('app_font/family', section='appearance')
        font_size = int(self.get_conf('app_font/size', section='appearance'))

        # Remove padding and border for QStackedWidget (used in Plots
        # and the Variable Explorer)
        css['QStackedWidget'].setValues(
            border='0px',
            padding='0px',
        )

        # Remove margin when pressing buttons
        css["QToolButton:pressed"].setValues(
            margin='0px'
        )

        # Remove border, padding and spacing for main toolbar
        css.QToolBar.setValues(
            borderBottom='0px',
            padding='0px',
            spacing='0px',
        )

        # Remove margins around separators and decrease size a bit
        css['QMainWindow::separator:horizontal'].setValues(
            marginTop='0px',
            marginBottom='0px',
            # This is summed to the separator padding (2px)
            width="3px",
            # Hide image because the default image is not visible at this size
            image="none"
        )

        css['QMainWindow::separator:vertical'].setValues(
            marginLeft='0px',
            marginRight='0px',
            # This is summed to the separator padding (2px)
            height='3px',
            # Hide image because the default image is not visible at this size
            image="none"
        )

        # Increase padding and fix disabled color for QPushButton's
        css.QPushButton.setValues(padding=AppStyle.QPushButtonPadding)

        for state in ['disabled', 'checked', 'checked:disabled']:
            css[f'QPushButton:{state}'].setValues(
                padding=AppStyle.QPushButtonPadding,
            )

            # This is especially necessary in the light theme because the
            # contrast between the background and text colors is too small
            if state in ['disabled', 'checked:disabled']:
                css[f"QPushButton:{state}"].setValues(
                    color=SpyderPalette.COLOR_TEXT_3,
                )

        # Adjust QToolButton style to our needs.
        # This affects not only the pane toolbars but also the
        # find/replace widget, the finder in the Variable Explorer,
        # and all QToolButton's that are not part of the main toolbar.
        for element in ['QToolButton', 'QToolButton:disabled']:
            css[f'{element}'].setValues(
                backgroundColor='transparent'
            )

        for state in ['hover', 'pressed', 'checked', 'checked:hover']:
            if state == 'hover':
                color = SpyderPalette.COLOR_BACKGROUND_2
            else:
                color = SpyderPalette.COLOR_BACKGROUND_3
            css[f'QToolButton:{state}'].setValues(
                backgroundColor=color
            )

        # Adjust padding of QPushButton's in QDialog's
        for widget in ["QPushButton", "QPushButton:disabled"]:
            css[f"QDialogButtonBox {widget}"].setValues(
                padding=(
                    AppStyle.QPushButtonPadding
                    if (MAC or WIN)
                    else
                    f"{AppStyle.MarginSize + 1}px {AppStyle.MarginSize}px"
                ),
                # This width comes from QDarkstyle but it's too big on Mac
                minWidth="50px" if WIN else ("60px" if MAC else "80px"),
            )

        css["QDialogButtonBox QPushButton:!default"].setValues(
            padding=(
                AppStyle.QPushButtonPadding
                if (MAC or WIN)
                else
                f"{AppStyle.MarginSize + 1}px {AppStyle.MarginSize}px"
            ),
            # This width comes from QDarkstyle but it's too big on Mac
            minWidth="50px" if WIN else ("60px" if MAC else "80px"),
        )

        # Remove icons in QMessageBoxes
        css["QDialogButtonBox"]["dialogbuttonbox-buttons-have-icons"].setValue(
            "0"
        )

        # Set font for widgets that don't inherit it from the application
        # This is necessary for spyder-ide/spyder#5942.
        for widget in ['QToolTip', 'QDialog', 'QListView', 'QTreeView',
                       'QHeaderView::section', 'QTableView']:
            css[f'{widget}'].setValues(
                fontFamily=font_family,
                fontSize=f'{font_size}pt'
            )

        # Make lineedits have *almost* the same height as our comboboxes. This
        # is not perfect because (oddly enough) Qt doesn't set the same height
        # for both when using the same value, but it's close enough.
        css.QLineEdit.setValues(
            minHeight=f'{AppStyle.ComboBoxMinHeight - 0.25}em'
        )

        # Do the same for spinboxes
        css.QSpinBox.setValues(
            minHeight=f'{AppStyle.ComboBoxMinHeight - 0.25}em'
        )

        # Remove border in QGroupBox to avoid the "boxes within boxes"
        # antipattern. Also, increase its title font in one point to make it
        # more relevant.
        css.QGroupBox.setValues(
            border='0px',
            fontSize=f'{font_size + 1}pt',
        )

        # Increase separation between title and content of QGroupBoxes and fix
        # its alignment.
        css['QGroupBox::title'].setValues(
            paddingTop='-0.3em',
            left='0px',
        )

        # Decrease splitter handle size to be a bit smaller than QMainWindow
        # separators.
        css['QSplitter::handle'].setValues(
            padding="0px",
        )

        css['QSplitter::handle:horizontal'].setValues(
            width="5px",
            image="none"
        )

        css['QSplitter::handle:vertical'].setValues(
            height="5px",
            image="none"
        )

        # Make splitter handle color match the one of QMainWindow separators
        css['QSplitter::handle:hover'].setValues(
            backgroundColor=SpyderPalette.COLOR_BACKGROUND_6,
        )

        # Add padding to tooltips
        css.QToolTip.setValues(
            padding="1px 2px",
        )

        # Add padding to tree widget items to make them look better
        css["QTreeWidget::item"].setValues(
            padding=f"{AppStyle.MarginSize - 1}px 0px",
        )

        css["QTreeView::item"].setValues(
            padding=f"{AppStyle.MarginSize - 1}px 0px",
        )

        # Barre de statut a la couleur de fond de l'editeur (ajout SmartOS, cf.
        # Commun/scripts/patch_spyder_colors.py), comme la barre d'outils et les separateurs.
        smartos_background = smartos_editor_background()
        css.QStatusBar.setValues(
            background=smartos_background,
            backgroundColor=smartos_background,
            border=f'1px solid {smartos_background}',
        )

        # Barres de defilement sans fleches (ajout SmartOS, cf. patch_spyder_colors.py) : la
        # gouttiere occupe toute la longueur, la marge de 16 px reservee aux fleches disparait.
        # Gouttiere SANS contour (« peux-tu enlever les contours de toutes les barres de
        # defilement », l'utilisateur, 31/10/2026 ; il etait a demi transparent depuis le 11/10).
        # Gouttiere TRANSPARENTE (meme jour : « il faut aussi que le fond des barres de
        # defilement s'eclaircisse comme le fond des fenetres quand elles ont le focus. tu ne
        # peux pas juste mettre le fond transparent ? ») : on y voit le fond du widget qui la
        # porte, eclairci au focus (banc du 31/10 : editeur et vues, gouttiere = fond de la vue).
        # Curseur sans contour, et barre affinee de 16 a 12px (curseur de 6px).
        for orientation, epaisseur in (('vertical', 'width'), ('horizontal', 'height')):
            css[f'QScrollBar:{orientation}'].setValues(
                margin='2px', border='0px', backgroundColor='transparent',
                **{epaisseur: '12px'}
            )
            for etat in ('', ':hover', ':focus'):
                css[f'QScrollBar::handle:{orientation}{etat}'].setValues(border='0px')
            for ligne in ('add-line', 'sub-line'):
                for etat in ('', ':hover', ':on'):
                    css[f'QScrollBar::{ligne}:{orientation}{etat}'].setValues(
                        width='0px', height='0px', margin='0px'
                    )
        # Conteneurs des barres transparents eux aussi : la regle QWidget de QDarkStyle leur donne
        # un fond opaque #19232D, que la gouttiere transparente laissait voir dans l'editeur et la
        # console IPython (constat de l'utilisateur le 31/10/2026). Qt les nomme ainsi
        # (QAbstractScrollAreaScrollBarContainer). Banc du meme jour, vrai CodeEditor et vraie
        # console qtconsole : gouttiere = fond eclairci au focus, #19232D sans la regle.
        # Selecteur [objectName=...] et non #nom : qstylizer change les _ d'un #nom en -.
        for conteneur in ('qt_scrollarea_vcontainer', 'qt_scrollarea_hcontainer'):
            css.QWidget[f'[objectName="{conteneur}"]'].setValues(backgroundColor='transparent')

        # Separateurs de docks a la couleur de fond de l'editeur (ajout SmartOS, cf.
        # Commun/scripts/patch_spyder_colors.py). L'etat :hover reste volontairement distinct.
        css['QMainWindow::separator'].setValues(
            backgroundColor=smartos_editor_background()
        )

        # Vues arbre, liste et table eclaircies quand elles ont le focus (ajout SmartOS, cf.
        # patch_spyder_colors.py), comme les volets des greffons Claude et Konsole : demande de
        # l'utilisateur, 11/10/2026 (explorateur de fichiers, plan, recherche...).
        from qtpy.QtGui import QColor
        for view in ['QTreeView', 'QListView', 'QTableView', 'QColumnView']:
            css[f'{view}:focus'].setValues(backgroundColor=QColor(
                SpyderPalette.COLOR_BACKGROUND_1).lighter(SMARTOS_ECLAIRCISSEMENT).name())


APP_STYLESHEET = AppStylesheet()

# =============================================================================
# ---- Toolbar stylesheets
# =============================================================================
class ApplicationToolbarStylesheet(SpyderStyleSheet):
    """Stylesheet for application toolbars."""

    BUTTON_WIDTH = '47px'
    BUTTON_HEIGHT = '47px'
    BUTTON_MARGIN_LEFT = '3px'
    BUTTON_MARGIN_RIGHT = '3px'

    def set_stylesheet(self):
        css = self.get_stylesheet()

        # Main background color
        css.QToolBar.setValues(
            backgroundColor=SpyderPalette.COLOR_BACKGROUND_4
        )

        # Adjust QToolButton to follow the main toolbar style.
        css.QToolButton.setValues(
            width=self.BUTTON_WIDTH,
            height=self.BUTTON_HEIGHT,
            marginLeft=self.BUTTON_MARGIN_RIGHT,
            marginRight=self.BUTTON_MARGIN_RIGHT,
            border='0px',
            borderRadius='0px',
            padding='0px',
        )

        for state in ['hover', 'pressed', 'checked', 'checked:hover']:
            if state == 'hover':
                color = SpyderPalette.COLOR_BACKGROUND_5
            else:
                color = SpyderPalette.COLOR_BACKGROUND_6
            css[f'QToolBar QToolButton:{state}'].setValues(
                backgroundColor=color
            )

        # Remove indicator for popup mode
        css['QToolBar QToolButton::menu-indicator'].setValues(
            image='none'
        )

        # Barre d'outils principale a la couleur de fond de l'editeur (ajout SmartOS, cf.
        # Commun/scripts/patch_spyder_colors.py) au lieu de COLOR_BACKGROUND_4.
        css.QToolBar.setValues(
            backgroundColor=smartos_editor_background()
        )


class PanesToolbarStyleSheet(SpyderStyleSheet):
    """Stylesheet for pane toolbars."""

    # These values make buttons to be displayed at 44px according to Gammaray
    BUTTON_WIDTH = '37px'
    BUTTON_HEIGHT = '37px'

    def set_stylesheet(self):
        css = self.get_stylesheet()

        css.QToolBar.setValues(
            spacing='4px'
        )

        css.QToolButton.setValues(
            height=self.BUTTON_HEIGHT,
            width=self.BUTTON_WIDTH,
            border='0px',
            borderRadius='0px',
            margin='0px'
        )

        # Remove indicator for popup mode
        css['QToolButton::menu-indicator'].setValues(
            image='none'
        )


APP_TOOLBAR_STYLESHEET = ApplicationToolbarStylesheet()
PANES_TOOLBAR_STYLESHEET = PanesToolbarStyleSheet()


# =============================================================================
# ---- Tabbar stylesheets
# =============================================================================
class BaseTabBarStyleSheet(SpyderStyleSheet):
    """Base style for tabbars."""

    OBJECT_NAME = ''

    # Additional border for scroll buttons
    SCROLL_BUTTONS_BORDER_WIDTH = '0px'

    # Position for the scroll buttons additional border
    SCROLL_BUTTONS_BORDER_POS = ''

    def set_stylesheet(self):
        css = self.get_stylesheet()
        buttons_color = SpyderPalette.COLOR_BACKGROUND_1

        # Set style for scroll buttons
        css[f'QTabBar{self.OBJECT_NAME} QToolButton'].setValues(
            background=buttons_color,
            borderRadius='0px',
        )

        if self.SCROLL_BUTTONS_BORDER_POS == 'right':
            css[f'QTabBar{self.OBJECT_NAME} QToolButton'].setValues(
                borderRight=(
                    f'{self.SCROLL_BUTTONS_BORDER_WIDTH} solid {buttons_color}'
                )
            )
        else:
            css[f'QTabBar{self.OBJECT_NAME} QToolButton'].setValues(
                borderBottom=(
                    f'{self.SCROLL_BUTTONS_BORDER_WIDTH} solid {buttons_color}'
                )
            )

        # Hover and pressed state for scroll buttons
        for state in ['hover', 'pressed', 'checked', 'checked:hover']:
            if state == 'hover':
                color = SpyderPalette.COLOR_BACKGROUND_2
            else:
                color = SpyderPalette.COLOR_BACKGROUND_3
            css[f'QTabBar{self.OBJECT_NAME} QToolButton:{state}'].setValues(
                background=color
            )

        # Set width for scroll buttons
        css['QTabBar::scroller'].setValues(
            width='66px',
        )


class PanesTabBarStyleSheet(PanesToolbarStyleSheet, BaseTabBarStyleSheet):
    """Stylesheet for pane tabbars"""

    TOP_MARGIN = '12px'
    OBJECT_NAME = '#pane-tabbar'
    SCROLL_BUTTONS_BORDER_WIDTH = '5px'
    SCROLL_BUTTONS_BORDER_POS = 'right'

    def set_stylesheet(self):
        # Calling super().set_stylesheet() here doesn't work.
        PanesToolbarStyleSheet.set_stylesheet(self)
        BaseTabBarStyleSheet.set_stylesheet(self)
        css = self.get_stylesheet()

        # This removes a white dot that appears to the left of right corner
        # widgets
        css.QToolBar.setValues(
            marginLeft='-3px' if WIN else '-1px',
        )

        # QTabBar forces the corner widgets to be smaller than they should.
        # be. The added top margin allows the toolbuttons to expand to their
        # normal size.
        # See: spyder-ide/spyder#13600
        css['QTabBar::tab'].setValues(
            marginTop=self.TOP_MARGIN,
            paddingTop='4px',
            paddingBottom='4px',
            paddingLeft='4px' if MAC else '10px',
            paddingRight='10px' if MAC else '4px'
        )

        if MAC:
            # Show tabs left-aligned on Mac and remove spurious
            # pixel to the left.
            css.QTabBar.setValues(
                alignment='left',
                marginLeft='-1px'
            )

            css['QTabWidget::tab-bar'].setValues(
                alignment='left',
            )
        else:
            # Remove spurious pixel to the left
            css.QTabBar.setValues(
                marginLeft='-3px' if WIN else '-1px'
            )

        # Fix minor visual glitch when hovering tabs
        # See spyder-ide/spyder#15398
        css['QTabBar::tab:hover'].setValues(
            paddingTop='3px',
            paddingBottom='3px',
            paddingLeft='3px' if MAC else '9px',
            paddingRight='9px' if MAC else '3px'
        )

        for state in ['selected', 'selected:hover']:
            css[f'QTabBar::tab:{state}'].setValues(
                paddingTop='4px',
                paddingBottom='3px',
                paddingLeft='4px' if MAC else '10px',
                paddingRight='10px' if MAC else '4px'
            )

        # Remove border between selected tab and pane below
        css['QTabWidget::pane'].setValues(
            borderTop='0px',
        )

        # Adjust margins of corner widgets
        css['QTabWidget::left-corner'].setValues(
            top='-1px',
        )

        css['QTabWidget::right-corner'].setValues(
            top='-1px',
            right='-3px' if WIN else '-1px'
        )

        # Make scroll buttons height match the one of tabs
        css[f'QTabBar{self.OBJECT_NAME} QToolButton'].setValues(
            marginTop=self.TOP_MARGIN,
        )

        # Make scroll button icons smaller on Windows and Mac
        if WIN or MAC:
            css[f'QTabBar{self.OBJECT_NAME} QToolButton'].setValues(
                padding=f'{5 if WIN else 7}px',
            )

        # Onglet actif en bleu quand son volet a le focus (ajout SmartOS, cf.
        # patch_spyder_colors.py) : contour a la couleur du liseret de focus de qdarkstyle, fond
        # eclairci comme le contenu du volet. La propriete smartos_focus est posee sur la barre
        # par spyder/widgets/tabs.py (patch_spyder_focus_volet.py), qui suit le focus.
        from qtpy.QtGui import QColor
        for state in ['selected', 'selected:hover']:
            css[f'QTabBar{self.OBJECT_NAME}[smartos_focus="true"]::tab:{state}'].setValues(
                borderColor=SpyderPalette.COLOR_ACCENT_3,
                backgroundColor=QColor(smartos_editor_background()).lighter(
                    SMARTOS_ECLAIRCISSEMENT).name(),
            )

        # Onglet actif ouvert sur son volet (ajout SmartOS, cf. patch_spyder_colors.py) : il a un
        # contour en haut, a gauche et a droite, pas en bas, et le cadre du volet s'interrompt
        # sous lui. Le volet remonte de 1px sous la barre (top) pour que la derniere ligne de
        # l'onglet actif, au fond de l'editeur, recouvre le trait haut du cadre (1px partout
        # depuis le 11/10/2026 ; avec 2px, les onglets descendaient trop bas) ; la barre et les
        # autres onglets deviennent transparents et s'arretent 1px au-dessus. Le premier onglet
        # perd 1px de la marge gauche de qdarkstyle (2px) : contour de l'onglet et cadre du volet
        # sur la meme verticale (mesure en documentMode, celui des vrais volets). Un onglet seul
        # est :only-one et non :first : sans lui, les volets a un seul onglet (console, Claude,
        # Terminal) gardaient 1px de decalage (signale par l'utilisateur le 12/10/2026). Le coin
        # haut-gauche du cadre devient droit sous le flanc du premier onglet ACTIF, sinon son
        # arrondi de 4px decroche ; en documentMode ce cadre n'est pas ::pane mais la bordure de
        # la page (QAbstractScrollArea de qdarkstyle), d'ou la regle en cascade sur les pages. Le
        # coin haut-droit aussi, sous un onglet actif qui touche le bord droit du volet. Ailleurs
        # les deux coins restent arrondis (« le contour de l'editeur n'a pas les coins haut-gauche
        # et haut-droit arrondis », l'utilisateur, 01/11/2026) : les proprietes smartos_coin_*
        # sont posees sur la page par TabBar (patch_spyder_arrondi_onglet.py). ::pane perd sa
        # bordure droite (invisible, mais elle rentrait la page de 1px : le flanc d'un onglet au
        # bord droit tombait a cote du bord droit du cadre, mesure au banc le 12/10/2026).
        # padding-bottom compense le soulignement de 3px retire : texte au meme niveau.
        css['QTabWidget::pane'].setValues(
            top='-1px', borderTopLeftRadius='0px', borderRight='0px')
        css['QAbstractScrollArea[smartos_coin_gauche="true"]'].setValues(
            borderTopLeftRadius='0px')
        css['QAbstractScrollArea[smartos_coin_droit="true"]'].setValues(
            borderTopRightRadius='0px')
        css[f'QTabBar{self.OBJECT_NAME}'].setValues(background='transparent')
        css[f'QTabBar{self.OBJECT_NAME}::tab'].setValues(
            marginBottom='1px', background='transparent', borderBottomColor='transparent')
        for position in ['first', 'only-one']:  # un onglet seul n'est pas :first
            css[f'QTabBar{self.OBJECT_NAME}::tab:{position}'].setValues(marginLeft='1px')
        for state in ['selected', 'selected:hover']:
            css[f'QTabBar{self.OBJECT_NAME}::tab:{state}'].setValues(
                backgroundColor=smartos_editor_background(),
                border=f'1px solid {SpyderPalette.COLOR_BACKGROUND_4}',
                borderBottom='0px',
                borderTopLeftRadius='4px',
                borderTopRightRadius='4px',
                marginBottom='0px',
                paddingBottom='7px',
            )

        # Onglet survole eclairci, sans contour bleu (ajout SmartOS, cf. patch_spyder_colors.py).
        # Demande de l'utilisateur, 24/10/2026 : « quand un onglet est survole, son contour prend
        # le meme bleu que l'onglet qui a le focus. On ne peut pas juste se contenter de
        # l'eclaircissement du fond ? » Le bleu venait de qdarkstyle (::tab:top:!selected:hover).
        # Le contour devient transparent plutot que nul : memes largeurs, l'onglet ne bouge pas.
        from qtpy.QtGui import QColor
        css[f'QTabBar{self.OBJECT_NAME}::tab:!selected:hover'].setValues(
            borderColor='transparent',
            backgroundColor=QColor(smartos_editor_background()).lighter(
                SMARTOS_ECLAIRCISSEMENT).name(),
        )


class BaseDockTabBarStyleSheet(BaseTabBarStyleSheet):
    """Base style for dockwidget tabbars."""

    SCROLL_BUTTONS_BORDER_WIDTH = '2px'
    SCROLL_BUTTONS_PADDING = 7 if WIN else 9

    def set_stylesheet(self):
        super().set_stylesheet()

        # Main constants
        css = self.get_stylesheet()

        # Center tabs to differentiate them from the regular ones.
        # See spyder-ide/spyder#9763 for details.
        css.QTabBar.setValues(
            alignment='center'
        )

        css['QTabWidget::tab-bar'].setValues(
            alignment='center'
        )

        # Style for selected tabs
        css['QTabBar::tab:selected'].setValues(
            color=(
                SpyderPalette.COLOR_TEXT_1 if is_dark_interface() else
                SpyderPalette.COLOR_BACKGROUND_1
            ),
            backgroundColor=SpyderPalette.SPECIAL_TABS_SELECTED,
        )

        # Make scroll button icons smaller on Windows and Mac
        if WIN or MAC:
            css['QTabBar QToolButton'].setValues(
                padding=f'{self.SCROLL_BUTTONS_PADDING}px',
            )


class SpecialTabBarStyleSheet(BaseDockTabBarStyleSheet):
    """
    Style for special tab bars.

    Notes
    -----
    This is the base class for horizontal tab bars that follow the design
    discussed on issue spyder-ide/ux-improvements#4.
    """

    SCROLL_BUTTONS_BORDER_POS = 'right'

    def set_stylesheet(self):
        super().set_stylesheet()

        # -- Main constants
        css = self.get_stylesheet()
        margin_size = AppStyle.MarginSize

        # -- Basic style
        css['QTabBar::tab'].setValues(
            # Only add margin to the bottom
            margin=f'0px 0px {2 * margin_size}px 0px',
            # Border radius is added for specific tabs (see below)
            borderRadius='0px',
            # Remove a colored border added by QDarkStyle
            borderBottom='0px',
            # Padding for text inside tabs
            padding='4px 10px',
        )

        # -- Style for not selected tabs
        css['QTabBar::tab:!selected'].setValues(
            border='0px',
            backgroundColor=SpyderPalette.COLOR_BACKGROUND_4,
            borderLeft=f'1px solid {SpyderPalette.COLOR_BACKGROUND_4}',
            borderRight=f'1px solid {SpyderPalette.SPECIAL_TABS_SEPARATOR}',
        )

        css['QTabBar::tab:!selected:hover'].setValues(
            backgroundColor=SpyderPalette.COLOR_BACKGROUND_5,
            borderLeftColor=SpyderPalette.COLOR_BACKGROUND_5
        )

        # -- Style for the not selected tabs to the right and left of the
        # selected one.
        # Note: For some strange reason, Qt uses the `next-selected` state for
        # the left tab.
        css['QTabBar::tab:next-selected'].setValues(
            borderRightColor=SpyderPalette.COLOR_BACKGROUND_4,
        )

        css['QTabBar::tab:next-selected:hover'].setValues(
            borderRightColor=SpyderPalette.SPECIAL_TABS_SEPARATOR,
            backgroundColor=SpyderPalette.COLOR_BACKGROUND_5
        )

        css['QTabBar::tab:previous-selected'].setValues(
            borderLeftColor=SpyderPalette.COLOR_BACKGROUND_4,
        )

        css['QTabBar::tab:previous-selected:hover'].setValues(
            borderLeftColor=SpyderPalette.SPECIAL_TABS_SEPARATOR,
            backgroundColor=SpyderPalette.COLOR_BACKGROUND_5
        )

        # -- First and last tabs have rounded borders
        css['QTabBar::tab:first'].setValues(
            borderTopLeftRadius=SpyderPalette.SIZE_BORDER_RADIUS,
            borderBottomLeftRadius=SpyderPalette.SIZE_BORDER_RADIUS,
        )

        css['QTabBar::tab:last'].setValues(
            borderTopRightRadius=SpyderPalette.SIZE_BORDER_RADIUS,
            borderBottomRightRadius=SpyderPalette.SIZE_BORDER_RADIUS,
        )

        # -- Last tab doesn't need to show the separator
        css['QTabBar::tab:last:!selected'].setValues(
            borderRightColor=SpyderPalette.COLOR_BACKGROUND_4
        )

        css['QTabBar::tab:last:!selected:hover'].setValues(
            borderRightColor=SpyderPalette.COLOR_BACKGROUND_5,
            backgroundColor=SpyderPalette.COLOR_BACKGROUND_5
        )

        # -- Set bottom margin for scroll buttons.
        css['QTabBar QToolButton'].setValues(
            marginBottom=f'{2 * margin_size}px',
        )


class PreferencesTabBarStyleSheet(SpecialTabBarStyleSheet, SpyderFontsMixin):
    """Style for tab bars in our Preferences dialog."""

    # This is necessary because this class needs to access fonts
    SET_STYLESHEET_AT_INIT = False

    def set_stylesheet(self):
        super().set_stylesheet()

        # Main constants
        css = self.get_stylesheet()
        font = self.get_font(SpyderFontType.Interface, font_size_delta=1)

        # Set font size to be one point bigger than the regular text.
        css.QTabBar.setValues(
            fontSize=f'{font.pointSize()}pt',
        )

        # Make scroll buttons a bit bigger on Windows and Mac (this has no
        # effect on Linux).
        if WIN or MAC:
            css['QTabBar QToolButton'].setValues(
                padding=f'{self.SCROLL_BUTTONS_PADDING - 1}px',
            )

        # Increase padding around text because we're using a larger font.
        css['QTabBar::tab'].setValues(
            padding='6px 10px',
        )

        # Remove border and add padding for content inside tabs
        css['QTabWidget::pane'].setValues(
            border='0px',
            paddingTop=f'{AppStyle.InnerContentPadding}px',
            paddingLeft=f'{3 * AppStyle.MarginSize}px',
            paddingRight=f'{3 * AppStyle.MarginSize}px',
        )


class HorizontalDockTabBarStyleSheet(SpecialTabBarStyleSheet):
    """Style for horizontal dockwidget tab bars."""

    def set_stylesheet(self):
        super().set_stylesheet()

        # Main constants
        css = self.get_stylesheet()
        margin_size = AppStyle.MarginSize

        # Tabs style
        css['QTabBar::tab'].setValues(
            # No margins to left/right but top/bottom to separate tabbar from
            # the dockwidget areas.
            # Notes:
            # * Top margin is half the one at the bottom so that we can show
            #   a bottom margin on dockwidgets that are not tabified.
            # * The other half is added through the _margin_bottom attribute of
            #   PluginMainWidget.
            margin=f'{margin_size}px 0px {2 * margin_size}px 0px',
            # Remove a colored border added by QDarkStyle
            borderTop='0px',
        )

        # Add margin to first and last tabs to avoid them touching the left and
        # right dockwidget areas, respectively.
        css['QTabBar::tab:first'].setValues(
            marginLeft=f'{2 * margin_size}px',
        )

        css['QTabBar::tab:last'].setValues(
            marginRight=f'{2 * margin_size}px',
        )

        # Make top and bottom margins for scroll buttons even.
        # This is necessary since the tabbar top margin is half the one at the
        # bottom (see the notes in the 'QTabBar::tab' style above).
        css['QTabBar QToolButton'].setValues(
            marginTop='0px',
            marginBottom=f'{margin_size}px',
        )


class VerticalDockTabBarStyleSheet(BaseDockTabBarStyleSheet):
    """Style for vertical dockwidget tab bars."""

    SCROLL_BUTTONS_BORDER_POS = 'bottom'

    def set_stylesheet(self):
        super().set_stylesheet()

        # -- Main constants
        css = self.get_stylesheet()
        margin_size = AppStyle.MarginSize

        # -- Basic style
        css['QTabBar::tab'].setValues(
            # No margins to top/bottom but left/right to separate tabbar from
            # the dockwidget areas
            margin=f'0px {2 * margin_size}px',
            # Border radius is added for specific tabs (see below)
            borderRadius='0px',
            # Remove colored borders added by QDarkStyle
            borderLeft='0px',
            borderRight='0px',
            # Padding for text inside tabs
            padding='10px 4px',
        )

        # -- Style for not selected tabs
        css['QTabBar::tab:!selected'].setValues(
            border='0px',
            backgroundColor=SpyderPalette.COLOR_BACKGROUND_4,
            borderTop=f'1px solid {SpyderPalette.COLOR_BACKGROUND_4}',
            borderBottom=f'1px solid {SpyderPalette.SPECIAL_TABS_SEPARATOR}',
        )

        css['QTabBar::tab:!selected:hover'].setValues(
            backgroundColor=SpyderPalette.COLOR_BACKGROUND_5,
            borderTopColor=SpyderPalette.COLOR_BACKGROUND_5,
        )

        # -- Style for the not selected tabs above and below the selected one.
        css['QTabBar::tab:next-selected'].setValues(
            borderBottomColor=SpyderPalette.COLOR_BACKGROUND_4,
        )

        css['QTabBar::tab:next-selected:hover'].setValues(
            borderBottomColor=SpyderPalette.SPECIAL_TABS_SEPARATOR,
            backgroundColor=SpyderPalette.COLOR_BACKGROUND_5
        )

        css['QTabBar::tab:previous-selected'].setValues(
            borderTopColor=SpyderPalette.COLOR_BACKGROUND_4,
        )

        css['QTabBar::tab:previous-selected:hover'].setValues(
            borderTopColor=SpyderPalette.SPECIAL_TABS_SEPARATOR,
            backgroundColor=SpyderPalette.COLOR_BACKGROUND_5
        )

        # -- First and last tabs have rounded borders.
        # Also, add margin to avoid them touch the top and bottom borders,
        # respectively.
        css['QTabBar::tab:first'].setValues(
            borderTopLeftRadius=SpyderPalette.SIZE_BORDER_RADIUS,
            borderTopRightRadius=SpyderPalette.SIZE_BORDER_RADIUS,
            marginTop=f'{2 * margin_size}px',
        )

        css['QTabBar::tab:last'].setValues(
            borderBottomLeftRadius=SpyderPalette.SIZE_BORDER_RADIUS,
            borderBottomRightRadius=SpyderPalette.SIZE_BORDER_RADIUS,
            marginBottom=f'{2 * margin_size}px',
        )

        # -- Last tab doesn't need to show the separator
        css['QTabBar::tab:last:!selected'].setValues(
            borderBottomColor=SpyderPalette.COLOR_BACKGROUND_4
        )

        css['QTabBar::tab:last:!selected:hover'].setValues(
            borderBottomColor=SpyderPalette.COLOR_BACKGROUND_5,
            backgroundColor=SpyderPalette.COLOR_BACKGROUND_5
        )

        # -- Make style for scroll buttons match the horizontal one
        css['QTabBar QToolButton'].setValues(
            marginLeft=f'{margin_size}px',
            marginRight=f'{margin_size}px',
        )


PANES_TABBAR_STYLESHEET = PanesTabBarStyleSheet()
HORIZONTAL_DOCK_TABBAR_STYLESHEET = HorizontalDockTabBarStyleSheet()
VERTICAL_DOCK_TABBAR_STYLESHEET = VerticalDockTabBarStyleSheet()
PREFERENCES_TABBAR_STYLESHEET = PreferencesTabBarStyleSheet()


# =============================================================================
# ---- Style for special dialogs
# =============================================================================
class DialogStyle(SpyderFontsMixin):
    """Style constants for tour and about dialogs."""

    IconScaleFactor = 0.5
    BackgroundColor = SpyderPalette.COLOR_BACKGROUND_2
    BorderColor = SpyderPalette.COLOR_BACKGROUND_5

    @classproperty
    def _fs(cls):
        return cls.get_font(SpyderFontType.Interface).pointSize()

    @classproperty
    def TitleFontSize(cls):
        if WIN:
            return f"{cls._fs + 6}pt"
        elif MAC:
            return f"{cls._fs + 6}pt"
        else:
            return f"{cls._fs + 4}pt"

    @classproperty
    def ContentFontSize(cls):
        if WIN:
            return f"{cls._fs + 4}pt"
        elif MAC:
            return f"{cls._fs + 2}pt"
        else:
            return f"{cls._fs + 2}pt"

    @classproperty
    def ButtonsFontSize(cls):
        if WIN:
            return f"{cls._fs + 5}pt"
        elif MAC:
            return f"{cls._fs + 2}pt"
        else:
            return f"{cls._fs + 3}pt"

    @classproperty
    def ButtonsPadding(cls):
        if WIN:
            return f"{AppStyle.MarginSize + 1}px {5 * AppStyle.MarginSize}px"
        elif MAC:
            return f"{2 * AppStyle.MarginSize}px {4 * AppStyle.MarginSize}px"
        else:
            return f"{AppStyle.MarginSize + 1}px {AppStyle.MarginSize}px"


# ---- SmartOS (_smartos_feuille_app_cache) : feuille de style de l'application gardee sur disque --
# La construire demandait 78 ms a chaque lancement (analyse de la feuille de QDarkStyle en python
# pur). Voir spyder_patch/patch_spyder_feuille_app_cache.py du generator.
def _smartos_feuille_app_cache():
    import hashlib
    import json

    construire = AppStylesheet.to_string
    objet_amont = AppStylesheet.get_stylesheet

    def cle_de(self, brute):
        ingredients = [
            brute,
            sorted((nom, valeur) for nom in dir(SpyderPalette)
                   if not nom.startswith("_")
                   for valeur in [getattr(SpyderPalette, nom)] if isinstance(valeur, str)),
            self.get_conf('app_font/family', section='appearance'),
            self.get_conf('app_font/size', section='appearance'),
            AppStyle._fs, AppStyle.ComboBoxMinHeight, sys.platform,
        ]
        # Fond du theme de coloration de l'editeur : le correctif SmartOS des couleurs le pose
        # sur la barre d'etat et les separateurs (absent si ce correctif n'est pas applique).
        fond_editeur = globals().get("smartos_editor_background")
        if fond_editeur is not None:
            ingredients.append(fond_editeur())
        for fichier in (__file__, qstylizer.style.__file__):
            etat = os.stat(fichier)
            ingredients.append((etat.st_mtime_ns, etat.st_size))
        return hashlib.sha1(repr(ingredients).encode("utf-8")).hexdigest()

    def to_string(self):
        if self._stylesheet_as_string is not None:
            return self._stylesheet_as_string
        chemin = cle = None
        try:
            from spyder.config.base import get_conf_path

            chemin = get_conf_path("smartos_feuille_app.json")
            # Toujours appele : enregistre les ressources Qt que la feuille reference.
            cle = cle_de(self, qdarkstyle.load_stylesheet(palette=SpyderPalette))
            with open(chemin, encoding="utf-8") as fichier:
                garde = json.load(fichier)
            if garde["cle"] == cle and garde["feuille"]:
                self._smartos_objet_a_construire = True
                self._stylesheet_as_string = garde["feuille"]
                return self._stylesheet_as_string
        except Exception:
            pass
        feuille = construire(self)
        if cle is not None:
            try:
                provisoire = "%s.%d" % (chemin, os.getpid())
                with open(provisoire, "w", encoding="utf-8") as fichier:
                    json.dump({"cle": cle, "feuille": feuille}, fichier)
                os.replace(provisoire, chemin)
            except Exception:
                pass
        return feuille

    def get_stylesheet(self):
        if getattr(self, "_smartos_objet_a_construire", False):
            self._smartos_objet_a_construire = False
            self.set_stylesheet()
        return objet_amont(self)

    AppStylesheet.to_string = to_string
    AppStylesheet.get_stylesheet = get_stylesheet


_smartos_feuille_app_cache()
