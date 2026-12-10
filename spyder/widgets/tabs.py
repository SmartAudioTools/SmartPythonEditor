# -*- coding: utf-8 -*-
#
# Copyright © Spyder Project Contributors
# Licensed under the terms of the MIT License
# (see spyder/__init__.py for details)

"""Tabs widget"""

# pylint: disable=C0103
# pylint: disable=R0903
# pylint: disable=R0911
# pylint: disable=R0201

# Standard library imports
import os.path as osp

# Third party imports
from qdarkstyle.colorsystem import Gray
import qstylizer.style
from qtpy.QtCore import QEvent, QPoint, Qt, Signal, Slot, QSize
from qtpy.QtGui import QFontMetrics
from qtpy.QtWidgets import (
    QHBoxLayout, QLineEdit, QTabBar, QTabWidget, QToolButton, QWidget)

# Local imports
from spyder.api.shortcuts import SpyderShortcutsMixin
from spyder.api.translations import _
from spyder.api.widgets.menus import SpyderMenu
from spyder.config.gui import is_dark_interface
from spyder.utils.icon_manager import ima
from spyder.utils.misc import get_common_path
from spyder.utils.palette import SpyderPalette
from spyder.utils.qthelpers import (add_actions, create_action,
                                    create_toolbutton)
from spyder.utils.stylesheet import MAC, PANES_TABBAR_STYLESHEET, WIN


class EditTabNamePopup(QLineEdit):
    """Popup on top of the tab to edit its name."""

    def __init__(self, parent, split_char, split_index):
        """Popup on top of the tab to edit its name."""

        # Variables
        # Parent (main)
        self.main = parent if parent is not None else self.parent()
        self.split_char = split_char
        self.split_index = split_index

        # Track which tab is being edited
        self.tab_index = None

        # Track if any text has been typed
        self.has_typed = False

        # Track the initial tab text
        self.initial_text = None

        # Widget setup
        QLineEdit.__init__(self, parent=parent)

        # Slot to handle tab name update
        self.editingFinished.connect(self.edit_finished)

        # Even filter to catch clicks and ESC key
        self.installEventFilter(self)

        # Clean borders and no shadow to blend with tab
        self.setWindowFlags(
            Qt.Popup |
            Qt.FramelessWindowHint |
            Qt.NoDropShadowWindowHint
        )
        self.setFrame(False)

    def eventFilter(self, widget, event):
        """Catch clicks outside the object and ESC key press."""
        if (
            event.type() == QEvent.MouseButtonPress
            and not self.geometry().contains(event.globalPos())
        ):
            # Exit editing and change text
            self.hide()
            return True
        elif event.type() == QEvent.KeyPress and event.key() == Qt.Key_Escape:
            # Exit editing and restore initial text
            self.setText(self.initial_text)
            self.hide()
            return True
        elif event.type() == QEvent.KeyPress and event.text():
            # Remove left margin when the user starts typing to not crop long
            # names.
            if not self.has_typed:
                self.setTextMargins(0, 0, 0, 0)
                self.has_typed = True

        # Event is not interesting, raise to parent
        return QLineEdit.eventFilter(self, widget, event)

    def edit_tab(self, index):
        """Activate the edit tab."""
        self.has_typed = False

        # Sets focus, shows cursor
        self.setFocus()

        # Updates tab index
        self.tab_index = index

        # Gets tab size and adjust top margin
        rect = self.main.tabRect(index)
        top_margin = PANES_TABBAR_STYLESHEET.TOP_MARGIN.split('px')[0]
        rect.adjust(2, int(top_margin), 0, 0)

        # Sets size
        self.setFixedSize(rect.size())

        # Places on top of the tab
        self.move(self.main.mapToGlobal(rect.topLeft()))

        # Copies tab name and selects all
        self.initial_text = self.main.tabText(index)
        text = self.initial_text.replace('&', '')
        if self.split_char:
            text = text.split(self.split_char)[self.split_index]

        self.setText(text)
        self.selectAll()

        # Center text because it looks nicer.
        metrics = QFontMetrics(self.font())
        text_width = metrics.width(text) + self.font().pointSize()
        self.setTextMargins((rect.width() - text_width) // 2, 0, 0, 0)

        if not self.isVisible():
            # Makes editor visible
            self.show()

    def edit_finished(self):
        """On clean exit, update tab name."""
        # Hides editor
        self.hide()

        if isinstance(self.tab_index, int) and self.tab_index >= 0:
            # We are editing a valid tab, update name
            tab_text = str(self.text())
            self.main.setTabText(self.tab_index, tab_text)
            self.main.sig_name_changed.emit(tab_text)


class CloseTabButton(QToolButton):
    """Close button for our tabs."""

    SIZE = 16  # in pixels
    sig_clicked = Signal(int)

    def __init__(self, parent, index):
        super().__init__(parent)
        self.index = index

        # Icon and tooltip
        self.setIcon(ima.icon('fileclose'))
        self._tab_tooltip = ''

        # Size
        size = self.SIZE
        self.resize(size + 2, size + 6)
        # Croix de 14 px au lieu de 16 (ajout SmartOS, cf.
        # patch_spyder_close_tab_transparent.py) : le bouton, lui, garde sa taille.
        self.setIconSize(QSize(size - 2, size - 2))

        # Colors for different states
        # Croix d'onglet a fond transparent (ajout SmartOS, cf.
        # patch_spyder_close_tab_transparent.py) : deux ecritures du transparent, pour que la
        # comparaison _tab_color == _selected_tab_color distingue encore actif et inactif.
        self._selected_tab_color = 'transparent'
        self._not_selected_tab_color = 'rgba(0, 0, 0, 0)'

        self._hover_selected_tab_color = SpyderPalette.COLOR_BACKGROUND_6
        self._hover_not_selected_tab_color = SpyderPalette.COLOR_BACKGROUND_5

        self._clicked_selected_tab_color = (
            Gray.B70 if is_dark_interface() else Gray.B80
        )
        self._clicked_not_selected_tab_color = SpyderPalette.COLOR_BACKGROUND_6

        # To keep track of the tab's current color
        self._tab_color = self._selected_tab_color

        # Stylesheet
        self.css = qstylizer.style.StyleSheet()
        self.css.QToolButton.setValues(
            # Croix plus basse et plus a gauche (ajout SmartOS, cf.
            # patch_spyder_close_tab_transparent.py) : bas aligne sur le texte.
            marginTop='11px',
            marginBottom='-9px',
            marginLeft='-1px' if MAC else '-2px',
            marginRight='-3px' if MAC else '-2px',
            padding='0px',
            paddingTop='-5px' if (MAC or WIN) else '-8px',
            borderRadius='3px'
        )

        self._set_background_color(self._selected_tab_color)

        # Signals
        self.clicked.connect(lambda: self.sig_clicked.emit(self.index))

    def enterEvent(self, event):
        """Actions to take when hovering the widget with the mouse."""
        # Set background color on hover according to the tab one
        if self._tab_color == self._selected_tab_color:
            self._set_background_color(self._hover_selected_tab_color)
        else:
            self._set_background_color(self._hover_not_selected_tab_color)

        # Don't show tooltip on hover because it's annoying
        self._tab_tooltip = self.parent().tabToolTip(self.index)
        self.parent().setTabToolTip(self.index, '')

        super().enterEvent(event)

    def leaveEvent(self, event):
        """Actions to take when leaving the widget with the mouse."""
        # Restore background color
        if self._tab_color == self._selected_tab_color:
            self._set_background_color(self._selected_tab_color)
        else:
            self._set_background_color(self._not_selected_tab_color)

        # Restore tab tooltip
        self.parent().setTabToolTip(self.index, self._tab_tooltip)

        super().leaveEvent(event)

    def mousePressEvent(self, event):
        """Actions to take when clicking the widget."""
        # Set the clicked state for the button
        if self._tab_color == self._selected_tab_color:
            self._set_background_color(self._clicked_selected_tab_color)
        else:
            self._set_background_color(self._clicked_not_selected_tab_color)

        super().mousePressEvent(event)

    def set_selected_color(self):
        """Set background color when the tab is selected."""
        self._tab_color = self._selected_tab_color
        self._set_background_color(self._selected_tab_color)

    def set_not_selected_color(self):
        """Set background color when the tab is not selected."""
        self._tab_color = self._not_selected_tab_color
        self._set_background_color(self._not_selected_tab_color)

    def _set_background_color(self, background_color):
        """Auxiliary function to set the widget's background color."""
        self.css.setValues(backgroundColor=f'{background_color}')
        self.setStyleSheet(self.css.toString())


# Conge concave au pied de l'onglet actif (ajout SmartOS, cf.
# patch_spyder_arrondi_onglet.py) : peint par TabBar.paintEvent APRES celui de QTabBar,
# dans la bande sous les onglets, avec les couleurs de PanesTabBarStyleSheet.
from qtpy import QT5
from qtpy.QtCore import QRectF, QTimer
from qtpy.QtGui import QColor, QPainter, QPainterPath, QPen, QRegion
from qtpy.QtWidgets import QAbstractScrollArea, QStyle
from spyder.utils.stylesheet import (
    SMARTOS_ECLAIRCISSEMENT, smartos_editor_background)

SMARTOS_RAYON_CONGE = 5


def _smartos_onglet_tire(barre):
    # Pendant un glisser (setMovable), Qt peint l'onglet tire dans un widget enfant prive
    # (QMovableTabWidget, sans meta-objet propre : classe 'QWidget') qui suit la souris,
    # tandis que tabRect reste a la place d'origine. Rend ce widget, ou None hors glisser.
    # Les boutons d'onglet ont leur propre classe (CloseButton de Qt, CoinDOnglet du greffon
    # Claude). QWidget : deja importe en tete de tabs.py.
    for enfant in barre.children():
        if (isinstance(enfant, QWidget) and enfant.isVisible()
                and enfant.metaObject().className() == 'QWidget'):
            return enfant
    return None


def _smartos_touche_le_bord_droit(barre, zone):
    # Bord droit de l'onglet sur celui du QTabWidget (coordonnees du parent de la barre).
    parent = barre.parentWidget()
    return (parent is not None
            and barre.mapTo(parent, zone.topRight()).x() + 1 >= parent.width())


def _smartos_coins_du_cadre(barre):
    # Coins hauts du cadre de la page courante : carres sous un flanc SANS conge (premier
    # onglet a gauche, onglet au bord droit a droite), ou le flanc descend tout droit dans le
    # bord ; arrondis partout ailleurs. Proprietes dynamiques posees sur les
    # QAbstractScrollArea de la page (son cadre en documentMode), lues par la feuille de
    # PanesTabBarStyleSheet (patch_spyder_colors.py). Appele depuis paintEvent, qui suit
    # changement d'onglet, deplacement et redimensionnement ; le repolissage est differe d'un
    # tour de boucle (jamais pendant une peinture) et n'a lieu que si une valeur change.
    parent = barre.parentWidget()
    i = barre.currentIndex()
    if not isinstance(parent, QTabWidget) or i < 0:
        return
    page = parent.currentWidget()
    if page is None:
        return
    voulu = (i == 0, _smartos_touche_le_bord_droit(barre, barre.tabRect(i)))
    if (bool(page.property('smartos_coin_gauche')),
            bool(page.property('smartos_coin_droit'))) == voulu:
        return

    def appliquer():
        try:
            cadres = [page] + page.findChildren(QAbstractScrollArea)
        except RuntimeError:
            return  # page detruite entre-temps
        for cadre in cadres:
            cadre.setProperty('smartos_coin_gauche', voulu[0])
            cadre.setProperty('smartos_coin_droit', voulu[1])
            if isinstance(cadre, QAbstractScrollArea):
                cadre.style().unpolish(cadre)
                cadre.style().polish(cadre)
                cadre.update()

    # La page porte la valeur des maintenant : les peintures suivantes ne relancent rien.
    page.setProperty('smartos_coin_gauche', voulu[0])
    page.setProperty('smartos_coin_droit', voulu[1])
    QTimer.singleShot(0, appliquer)


def _smartos_peindre_conges(barre, peintre):
    # SpyderPalette : deja importe en tete de tabs.py.
    i = barre.currentIndex()
    if i < 0:
        return
    zone = barre.tabRect(i)
    # Flanc gauche sur la colonne de la bordure de l'onglet, decalee de la marge gauche de la
    # feuille (2px de qdarkstyle ; le premier onglet n'a pas de conge gauche).
    marge = 2
    tire = _smartos_onglet_tire(barre)
    if tire is not None:
        # L'onglet tire est l'onglet actif (la pression le selectionne). Qt le peint dans son
        # widget avec PM_TabBarTabOverlap de jeu de chaque cote, a la largeur qu'il avait a la
        # pression (tabRect peut changer ensuite) ; Qt 5 le peint en OnlyOneTab, donc avec la
        # marge 1px de ::tab:only-one (patch_spyder_colors.py). Mesure au banc, Qt 5 et 6.
        jeu = barre.style().pixelMetric(QStyle.PM_TabBarTabOverlap, None, barre)
        zone = tire.geometry().adjusted(jeu, 0, -jeu, 0)
        if QT5:
            marge = 1
    focus = bool(barre.property('smartos_focus'))
    bord = QColor(SpyderPalette.COLOR_ACCENT_3 if focus
                  else SpyderPalette.COLOR_BACKGROUND_4)
    # Un greffon qui teint ses onglets (couleur d'etat du greffon Claude) pose la teinte de
    # l'onglet actif, NON eclaircie, dans cette propriete : le conge prolonge l'onglet.
    fond = QColor(barre.property('smartos_fond_onglet') or smartos_editor_background())
    if focus:
        fond = fond.lighter(SMARTOS_ECLAIRCISSEMENT)
    rayon = SMARTOS_RAYON_CONGE
    # Le trait haut du cadre du volet est la derniere ligne de la barre (pane top:-1px) ; le
    # flanc droit est sur la derniere colonne de l'onglet, aucune marge a droite. Un
    # trait de 1px a son centre au milieu du pixel : l'arc part et arrive sur ces centres
    # (+ 0.5), sinon il bave sur deux pixels au lieu de prolonger les traits nets.
    ligne_cadre = barre.height() - 1
    gauche = zone.left() + marge
    droite = zone.right()
    cotes = [cote for cote in (-1, 1)
             if not ((cote < 0 and i == 0)
                     or (cote > 0 and _smartos_touche_le_bord_droit(barre, zone)))]
    if tire is not None:
        # Le widget de l'onglet tire est peint APRES la barre : ses flancs descendraient tout
        # droit sur le pied des conges. On lui retire, sous le depart des arcs, la bande qui va
        # de son bord a chaque flanc dote d'un conge (flanc compris) : la barre y peint seule.
        haut = ligne_cadre - rayon + 1 - tire.y()
        masque = QRegion(tire.rect())
        for cote in cotes:
            x = (gauche if cote < 0 else droite) - tire.x()
            masque -= QRegion(0 if cote < 0 else x, haut,
                              x + 1 if cote < 0 else tire.width() - x, tire.height())
        # setMask repeint la barre : sans ce test, chaque paintEvent en relance un (mesure).
        if masque != tire.mask():
            tire.setMask(masque)
    peintre.setRenderHint(QPainter.Antialiasing)
    peintre.setPen(QPen(bord, 1))
    for cote in cotes:
        flanc = gauche if cote < 0 else droite
        # Disque tangent au flanc et au trait du cadre, a l'exterieur de l'onglet : le fond de
        # l'onglet recouvre le coin entre l'arc et ces deux traits, bouts de traits compris
        # (sinon ils continuent tout droit et l'arc reste cache dans leur angle), puis l'arc.
        centre_x = flanc + 0.5 + cote * rayon
        centre_y = ligne_cadre + 0.5 - rayon
        cercle = QRectF(centre_x - rayon, centre_y - rayon, 2 * rayon, 2 * rayon)
        coin = QPainterPath()
        coin.addRect(QRectF(centre_x if cote < 0 else flanc, centre_y,
                            rayon + 0.5, rayon + 0.5))
        disque = QPainterPath()
        disque.addEllipse(cercle)
        peintre.fillPath(coin.subtracted(disque), fond)
        peintre.drawArc(cercle, (270 if cote < 0 else 180) * 16, 90 * 16)

class TabBar(QTabBar):
    """Tabs base class with drag and drop support"""
    sig_move_tab = Signal((int, int), (str, int, int))
    sig_name_changed = Signal(str)

    def __init__(self, parent, ancestor, rename_tabs=False, split_char='',
                 split_index=0):
        QTabBar.__init__(self, parent)
        self.ancestor = ancestor
        self.setObjectName('pane-tabbar')

        # Dragging tabs
        self.__drag_start_pos = QPoint()
        self.setAcceptDrops(True)
        self.setUsesScrollButtons(True)
        self.setMovable(True)

        # Tab name editor
        self.rename_tabs = rename_tabs
        if self.rename_tabs:
            # Creates tab name editor
            self.tab_name_editor = EditTabNamePopup(self, split_char,
                                                    split_index)
        else:
            self.tab_name_editor = None

        self.close_btn_side = QTabBar.LeftSide if MAC else QTabBar.RightSide

        # Signals
        self.currentChanged.connect(self._on_tab_changed)
        self.tabMoved.connect(self._on_tab_moved)

    def paintEvent(self, event):
        super().paintEvent(event)
        # Conge concave au pied de l'onglet actif (ajout SmartOS).
        peintre = QPainter(self)
        _smartos_peindre_conges(self, peintre)
        peintre.end()
        # Coins hauts du cadre de la page : arrondis sauf sous un flanc sans conge.
        _smartos_coins_du_cadre(self)

    def refresh_style(self):
        """Refresh the widget style."""
        self._on_tab_changed(self.currentIndex())

    def _on_tab_changed(self, index):
        """Actions to take when the current tab has changed."""
        # Repaint background color of close buttons
        for i in range(self.count()):
            close_btn: CloseTabButton = self.tabButton(i, self.close_btn_side)

            if close_btn:
                close_btn.index = i

                if i == index:
                    close_btn.set_selected_color()
                else:
                    close_btn.set_not_selected_color()

    def _on_tab_moved(self, index_from, index_to):
        """Actions to take when drag and drop a tab to a different place."""
        # Repaint background color of switched buttons
        close_btn_from = self.tabButton(index_from, self.close_btn_side)
        close_btn_to = self.tabButton(index_to, self.close_btn_side)

        if close_btn_from and close_btn_to:
            close_btn_from.index, close_btn_to.index = index_from, index_to
            close_btn_from.set_not_selected_color()
            close_btn_to.set_selected_color()

    def mousePressEvent(self, event):
        """Reimplement Qt method"""
        if event.button() == Qt.LeftButton:
            self.__drag_start_pos = QPoint(event.pos())
        QTabBar.mousePressEvent(self, event)

    def mouseMoveEvent(self, event):
        """Override Qt method"""
        # FIXME: This was added by Pierre presumably to move tabs
        # between plugins, but righit now it's breaking the regular
        # Qt drag behavior for tabs, so we're commenting it for
        # now
        #if event.buttons() == Qt.MouseButtons(Qt.LeftButton) and \
        #   (event.pos() - self.__drag_start_pos).manhattanLength() > \
        #        QApplication.startDragDistance():
        #    drag = QDrag(self)
        #    mimeData = QMimeData()#

        #    ancestor_id = to_text_string(id(self.ancestor))
        #    parent_widget_id = to_text_string(id(self.parentWidget()))
        #    self_id = to_text_string(id(self))
        #    source_index = to_text_string(self.tabAt(self.__drag_start_pos))

        #    mimeData.setData("parent-id", to_binary_string(ancestor_id))
        #    mimeData.setData("tabwidget-id",
        #                     to_binary_string(parent_widget_id))
        #    mimeData.setData("tabbar-id", to_binary_string(self_id))
        #    mimeData.setData("source-index", to_binary_string(source_index))

        #    drag.setMimeData(mimeData)
        #    drag.exec_()
        QTabBar.mouseMoveEvent(self, event)

    def dragEnterEvent(self, event):
        """Override Qt method"""
        mimeData = event.mimeData()
        formats = list(mimeData.formats())

        if (
            "parent-id" in formats
            and int(mimeData.data("parent-id")) == id(self.ancestor)
        ):
            event.acceptProposedAction()

        QTabBar.dragEnterEvent(self, event)

    def dropEvent(self, event):
        """Override Qt method"""
        mimeData = event.mimeData()
        index_from = int(mimeData.data("source-index"))
        index_to = self.tabAt(event.pos())
        if index_to == -1:
            index_to = self.count()
        if int(mimeData.data("tabbar-id")) != id(self):
            tabwidget_from = str(mimeData.data("tabwidget-id"))

            # We pass self object ID as a QString, because otherwise it would
            # depend on the platform: long for 64bit, int for 32bit. Replacing
            # by long all the time is not working on some 32bit platforms.
            # See spyder-ide/spyder#1094 and spyder-ide/spyder#1098.
            self.sig_move_tab[(str, int, int)].emit(tabwidget_from, index_from,
                                                    index_to)
            event.acceptProposedAction()
        elif index_from != index_to:
            self.sig_move_tab.emit(index_from, index_to)
            event.acceptProposedAction()
        QTabBar.dropEvent(self, event)

    def mouseDoubleClickEvent(self, event):
        """Override Qt method to trigger the tab name editor."""
        if self.rename_tabs is True and event.button() == Qt.LeftButton:
            # Tab index
            index = self.tabAt(event.pos())
            if index >= 0:
                # Tab is valid, call tab name editor
                self.tab_name_editor.edit_tab(index)
        else:
            # Event is not interesting, raise to parent
            QTabBar.mouseDoubleClickEvent(self, event)

    def tabInserted(self, index):
        """Actions to take when a new tab is added or inserted."""
        # Use our own close button because we can style it to our needs.
        close_button = CloseTabButton(self, index)

        # Request to close the tab when the close button is clicked
        close_button.sig_clicked.connect(self.tabCloseRequested)

        # Set close button
        self.setTabButton(index, self.close_btn_side, close_button)

    def tabRemoved(self, index):
        """Actions to take when a tab is removed."""
        # A tab removal makes the following ones to change their `index` (`-1`)
        # Following that, there is a need to update the `index` attribute that
        # the custom close button instances have. Otherwise, for example on the
        # Editor, an `IndexError` can be raised.
        # See spyder-ide/spyder#22033
        for i in range(index, self.count()):
            close_btn: CloseTabButton = self.tabButton(i, self.close_btn_side)

            if close_btn:
                close_btn.index = i


# Suivi du volet qui a le focus (ajout SmartOS, cf. patch_spyder_focus_volet.py) : la
# barre 'pane-tabbar' du volet qui contient le widget qui a le focus porte la propriete
# smartos_focus, que lit PanesTabBarStyleSheet (onglet actif en bleu).
_smartos_barre_focus = None
_smartos_suivi_branche = False


def _smartos_suivre_focus(_ancien, nouveau):
    global _smartos_barre_focus
    widget = nouveau
    while widget is not None and not (
            isinstance(widget, QTabWidget)
            and widget.tabBar().objectName() == 'pane-tabbar'):
        widget = widget.parentWidget()
    barre = widget.tabBar() if widget is not None else None
    if barre is _smartos_barre_focus:
        return
    for cible, etat in ((_smartos_barre_focus, False), (barre, True)):
        if cible is None:
            continue
        try:
            cible.setProperty('smartos_focus', etat)
            cible.style().unpolish(cible)
            cible.style().polish(cible)
            cible.update()
        except RuntimeError:
            pass  # barre deja detruite (volet ferme)
    _smartos_barre_focus = barre


class BaseTabs(QTabWidget):
    """TabWidget with context menu and corner widgets"""
    sig_close_tab = Signal(int)

    def __init__(self, parent, actions=None, menu=None,
                 corner_widgets=None, menu_use_tooltips=False):
        QTabWidget.__init__(self, parent)
        self.setTabBar(TabBar(self, parent))

        # Needed to prevent eliding tabs text on MacOS
        # See spyder-ide/spyder#18817
        self.setElideMode(Qt.ElideNone)
        self.tabBar().setObjectName('pane-tabbar')
        global _smartos_suivi_branche
        if not _smartos_suivi_branche:
            from qtpy.QtWidgets import QApplication
            QApplication.instance().focusChanged.connect(_smartos_suivre_focus)
            _smartos_suivi_branche = True

        self.corner_widgets = {}
        self.menu_use_tooltips = menu_use_tooltips

        if menu is None:
            self.menu = SpyderMenu(self)
            if actions:
                add_actions(self.menu, actions)
        else:
            self.menu = menu

        self.setStyleSheet(str(PANES_TABBAR_STYLESHEET))

        # Corner widgets
        if corner_widgets is None:
            corner_widgets = {}
        corner_widgets.setdefault(Qt.TopLeftCorner, [])
        corner_widgets.setdefault(Qt.TopRightCorner, [])

        self.browse_button = create_toolbutton(
            self, icon=ima.icon('browse_tab'), tip=_("Browse tabs"))
        self.browse_button.setStyleSheet(str(PANES_TABBAR_STYLESHEET))

        self.browse_tabs_menu = SpyderMenu(self)
        self.browse_button.setMenu(self.browse_tabs_menu)
        self.browse_button.setPopupMode(QToolButton.InstantPopup)
        self.browse_tabs_menu.aboutToShow.connect(self.update_browse_tabs_menu)
        corner_widgets[Qt.TopLeftCorner] += [self.browse_button]

        self.set_corner_widgets(corner_widgets)

        # Bouton "Browse tabs" masque (ajout SmartOS, cf.
        # Commun/scripts/patch_spyder_dock_browse_tabs.py) : navigation entre onglets jugee
        # inutile, retiree de tous les panneaux a onglets d'un coup (demande utilisateur).
        if hasattr(self, "browse_button"):
            self.browse_button.hide()

    def update_browse_tabs_menu(self):
        """Update browse tabs menu"""
        self.browse_tabs_menu.clear()
        names = []
        dirnames = []
        for index in range(self.count()):
            if self.menu_use_tooltips:
                text = str(self.tabToolTip(index))
            else:
                text = str(self.tabText(index))
            names.append(text)
            if osp.isfile(text):
                # Testing if tab names are filenames
                dirnames.append(osp.dirname(text))
        offset = None

        # If tab names are all filenames, removing common path:
        if len(names) == len(dirnames):
            common = get_common_path(dirnames)
            if common is None:
                offset = None
            else:
                offset = len(common)+1
                if offset <= 3:
                    # Common path is not a path but a drive letter...
                    offset = None

        for index, text in enumerate(names):
            tab_action = create_action(self, text[offset:],
                                       icon=self.tabIcon(index),
                                       toggled=lambda state, index=index:
                                               self.setCurrentIndex(index),
                                       tip=self.tabToolTip(index))
            tab_action.setChecked(index == self.currentIndex())
            self.browse_tabs_menu.addAction(tab_action)

    def set_corner_widgets(self, corner_widgets):
        """
        Set tabs corner widgets
        corner_widgets: dictionary of (corner, widgets)
        corner: Qt.TopLeftCorner or Qt.TopRightCorner
        widgets: list of widgets (may contains integers to add spacings)
        """
        assert isinstance(corner_widgets, dict)
        assert all(key in (Qt.TopLeftCorner, Qt.TopRightCorner)
                   for key in corner_widgets)
        self.corner_widgets.update(corner_widgets)
        for corner, widgets in list(self.corner_widgets.items()):
            cwidget = QWidget()
            cwidget.hide()

            # This removes some white dots in our tabs (not all but most).
            # See spyder-ide/spyder#15081
            cwidget.setObjectName('corner-widget')
            cwidget.setStyleSheet(
                "QWidget#corner-widget {border-radius: '0px'}")

            prev_widget = self.cornerWidget(corner)
            if prev_widget:
                prev_widget.close()
            self.setCornerWidget(cwidget, corner)
            clayout = QHBoxLayout()
            clayout.setContentsMargins(0, 0, 0, 0)
            for widget in widgets:
                if isinstance(widget, int):
                    clayout.addSpacing(widget)
                else:
                    clayout.addWidget(widget)
            cwidget.setLayout(clayout)
            cwidget.show()

    def add_corner_widgets(self, widgets, corner=Qt.TopRightCorner):
        self.set_corner_widgets({corner:
                                 self.corner_widgets.get(corner, [])+widgets})

    def get_offset_pos(self, event):
        """
        Add offset to position event to capture the mouse cursor
        inside a tab.
        """
        # This is necessary because event.pos() is the position in this
        # widget, not in the tabBar. see spyder-ide/spyder#12617
        tb = self.tabBar()
        point = tb.mapFromGlobal(event.globalPos())
        return tb.tabAt(point)

    def contextMenuEvent(self, event):
        """Override Qt method"""
        index = self.get_offset_pos(event)
        self.setCurrentIndex(index)
        if self.menu:
            self.menu.popup(event.globalPos())

    def mousePressEvent(self, event):
        """Override Qt method"""
        if event.button() == Qt.MidButton:
            index = self.get_offset_pos(event)
            if index >= 0:
                self.sig_close_tab.emit(index)
                event.accept()
                return
        QTabWidget.mousePressEvent(self, event)

    def keyPressEvent(self, event):
        """Override Qt method"""
        ctrl = event.modifiers() & Qt.ControlModifier
        key = event.key()
        handled = False
        if ctrl and self.count() > 0:
            index = self.currentIndex()
            if key == Qt.Key_PageUp or key == Qt.Key_8:
                if index > 0:
                    self.setCurrentIndex(index - 1)
                else:
                    self.setCurrentIndex(self.count() - 1)
                handled = True
            elif key == Qt.Key_PageDown or key == Qt.Key_9:
                if index < self.count() - 1:
                    self.setCurrentIndex(index + 1)
                else:
                    self.setCurrentIndex(0)
                handled = True
        if not handled:
            QTabWidget.keyPressEvent(self, event)

    def tab_navigate(self, delta=1):
        """Ctrl+Tab"""
        if delta > 0 and self.currentIndex() == self.count()-1:
            index = delta-1
        elif delta < 0 and self.currentIndex() == 0:
            index = self.count()+delta
        else:
            index = self.currentIndex()+delta
        self.setCurrentIndex(index)

    def set_close_function(self, func):
        """Setting Tabs close function
        None -> tabs are not closable"""
        state = func is not None
        if state:
            self.sig_close_tab.connect(func)
        try:
            # Assuming Qt >= 4.5
            QTabWidget.setTabsClosable(self, state)
            self.tabCloseRequested.connect(func)
        except AttributeError:
            # Workaround for Qt < 4.5
            close_button = create_toolbutton(self, triggered=func,
                                             icon=ima.icon('fileclose'),
                                             tip=_("Close current tab"))
            self.setCornerWidget(close_button if state else None)

    def refresh_style(self):
        """Refresh the widget style."""
        self.tabBar().refresh_style()


class Tabs(BaseTabs, SpyderShortcutsMixin):
    """BaseTabs widget with movable tabs and tab navigation shortcuts."""
    # Dummy CONF_SECTION to avoid a warning
    CONF_SECTION = ""

    # Signals
    move_data = Signal(int, int)
    move_tab_finished = Signal()
    sig_move_tab = Signal(str, str, int, int)

    def __init__(self, parent, actions=None, menu=None,
                 corner_widgets=None, menu_use_tooltips=False,
                 rename_tabs=False, split_char='',
                 split_index=0):
        BaseTabs.__init__(self, parent, actions, menu,
                          corner_widgets, menu_use_tooltips)
        SpyderShortcutsMixin.__init__(self)
        tab_bar = TabBar(self, parent,
                         rename_tabs=rename_tabs,
                         split_char=split_char,
                         split_index=split_index)
        tab_bar.sig_move_tab.connect(self.move_tab)
        tab_bar.sig_move_tab[(str, int, int)].connect(
            self.move_tab_from_another_tabwidget)
        self.setTabBar(tab_bar)

        self.register_shortcuts(parent)

    @Slot(int, int)
    def move_tab(self, index_from, index_to):
        """Move tab inside a tabwidget"""
        self.move_data.emit(index_from, index_to)

        tip, text = self.tabToolTip(index_from), self.tabText(index_from)
        icon, widget = self.tabIcon(index_from), self.widget(index_from)
        current_widget = self.currentWidget()

        self.removeTab(index_from)
        self.insertTab(index_to, widget, icon, text)
        self.setTabToolTip(index_to, tip)

        self.setCurrentWidget(current_widget)
        self.move_tab_finished.emit()

    @Slot(str, int, int)
    def move_tab_from_another_tabwidget(self, tabwidget_from,
                                        index_from, index_to):
        """Move tab from a tabwidget to another"""

        # We pass self object IDs as QString objs, because otherwise it would
        # depend on the platform: long for 64bit, int for 32bit. Replacing
        # by long all the time is not working on some 32bit platforms.
        # See spyder-ide/spyder#1094 and spyder-ide/spyder#1098.
        self.sig_move_tab.emit(tabwidget_from, str(id(self)),
                               index_from, index_to)

    def register_shortcuts(self, parent):
        """Register shortcuts for this widget."""
        shortcuts = (
            ("go to next file", lambda: self.tab_navigate(1), "editor"),
            ("go to previous file", lambda: self.tab_navigate(-1), "editor"),
            (
                "close file 1",
                lambda: self.sig_close_tab.emit(self.currentIndex()),
                "main",
            ),
            (
                "close file 2",
                lambda: self.sig_close_tab.emit(self.currentIndex()),
                "main",
            ),
        )

        for name, callback, context in shortcuts:
            self.register_shortcut_for_widget(
                name=name, triggered=callback, widget=parent, context=context
            )
